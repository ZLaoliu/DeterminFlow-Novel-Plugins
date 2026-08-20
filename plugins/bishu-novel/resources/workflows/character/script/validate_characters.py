"""Validate the layered character contract and emit a targeted workflow rejection."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any


TIERS = {"core", "long", "phase", "scene"}
PLACEHOLDERS = {"", "待定", "未知", "未填写", "暂无", "todo", "tbd", "unknown", "string", "null", "none"}
REPAIR_MARKER = "待补充（后续创作补全）"
REQUIRED_SKELETON = {
    "character_id", "name", "importance_tier", "story_function", "reader_function",
    "conflict_interface", "resource_or_leverage", "failure_consequence",
    "appearance_priority", "lifecycle", "user_locked_fields", "source", "relationships",
}
DEEP_FIELDS = {
    "character_id", "name", "importance_tier", "external_goal", "internal_need",
    "resources", "constraints", "decision_policy", "failure_mode", "adaptation_pattern",
    "choice_cost", "stance_change_trigger", "action_loop",
}


def empty(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip().lower() in PLACEHOLDERS
    if isinstance(value, (list, dict)):
        return not value
    return False


def load(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"JSON 无法读取: {exc}") from exc


def _stable_character_id(raw_id: str, name: str, used: set[str]) -> str:
    """Make a deterministic ASCII identity without losing the display name."""
    raw = str(raw_id or "").strip()
    if safe_id(raw) and raw not in used:
        return raw
    seed = name.strip() or raw or "character"
    digest = hashlib.sha1(seed.encode("utf-8")).hexdigest()[:10]
    candidate = f"char_{digest}"
    counter = 2
    while candidate in used:
        candidate = f"char_{digest}_{counter}"
        counter += 1
    return candidate


def _rewrite_identity_values(value: Any, id_map: dict[str, str], key: str = "") -> tuple[Any, bool]:
    """Rewrite machine identity references in related JSON without touching prose."""
    changed = False
    if isinstance(value, dict):
        result = {}
        for name, item in value.items():
            rewritten, item_changed = _rewrite_identity_values(item, id_map, name)
            if name in {"character_id", "target_id", "source_id"} and isinstance(rewritten, str):
                replacement = id_map.get(rewritten)
                if replacement and replacement != rewritten:
                    rewritten = replacement
                    item_changed = True
            result[name] = rewritten
            changed = changed or item_changed
        return result, changed
    if isinstance(value, list):
        result = []
        for item in value:
            rewritten, item_changed = _rewrite_identity_values(item, id_map, key)
            result.append(rewritten)
            changed = changed or item_changed
        return result, changed
    return value, False


def _repair_related_files(skeleton_path: Path, id_map: dict[str, str]) -> None:
    """Keep beliefs, voice and deep archives addressable after ID repair."""
    if not id_map:
        return
    character_root = skeleton_path.parent
    deep_dir = character_root / "deep"
    if deep_dir.is_dir():
        for old_id, new_id in id_map.items():
            old_path = deep_dir / f"{old_id}.json"
            new_path = deep_dir / f"{new_id}.json"
            if old_path.is_file() and old_path != new_path and not new_path.exists():
                old_path.replace(new_path)
    candidates = [character_root / "beliefs.json", character_root / "voice.json"]
    candidates.extend(deep_dir.glob("*.json") if deep_dir.is_dir() else [])
    for path in candidates:
        try:
            data = load(path)
            rewritten, changed = _rewrite_identity_values(data, id_map)
            if changed:
                path.write_text(json.dumps(rewritten, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        except (OSError, ValueError):
            continue


def _repair_skeleton(path: Path) -> Any:
    """Normalise deterministic shape errors without inventing characters."""
    data = load(path)
    if not isinstance(data, dict) or not isinstance(data.get("characters"), list):
        return data
    chars = [c for c in data["characters"] if isinstance(c, dict)]
    # Normalize IDs before relationship validation.  Models sometimes use a
    # Chinese display name as the machine key; replacing it deterministically
    # avoids an expensive upstream retry while retaining the original value.
    used: set[str] = set()
    id_map: dict[str, str] = {}
    changed = False
    for char in chars:
        old_id = str(char.get("character_id", "")).strip()
        new_id = _stable_character_id(old_id, str(char.get("name", "")), used)
        used.add(new_id)
        if old_id != new_id:
            char.setdefault("legacy_character_id", old_id)
            char["character_id"] = new_id
            changed = True
            if old_id:
                id_map[old_id] = new_id
    by_id = {str(c.get("character_id", "")).strip(): c for c in chars if c.get("character_id")}
    by_name = {str(c.get("name", "")).strip(): cid for cid, c in by_id.items() if c.get("name")}
    for char in chars:
        relationships = char.get("relationships")
        if relationships is None:
            char["relationships"] = []
            changed = True
            continue
        if isinstance(relationships, dict):
            relationships = [relationships]
            char["relationships"] = relationships
            changed = True
        if not isinstance(relationships, list):
            continue
        valid = []
        unresolved = list(char.get("unresolved_relationships") or []) if isinstance(char.get("unresolved_relationships"), list) else []
        for rel in relationships:
            if not isinstance(rel, dict):
                valid.append(rel)
                continue
            target = str(rel.get("target_id") or "").strip()
            if target in id_map:
                rel["target_id"] = id_map[target]
                target = id_map[target]
                changed = True
            # ``target`` is a legacy semantic field and may be an arbitrary
            # label; only explicit target_name/name are safe identity hints.
            name = str(rel.get("target_name") or rel.get("name") or "").strip()
            if not target and name in by_name:
                rel["target_id"] = by_name[name]
                target = by_name[name]
                changed = True
            if target and target not in by_id and name in by_name:
                rel["target_id"] = by_name[name]
                target = by_name[name]
                changed = True
            if target and target not in by_id:
                rel["unresolved_target"] = target
                unresolved.append(rel)
                changed = True
                continue
            valid.append(rel)
        if unresolved:
            char["unresolved_relationships"] = unresolved
        char["relationships"] = valid
    if changed:
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    _repair_related_files(path, id_map)
    return data


def _repair_deep(path: Path, skeleton: Any | None = None) -> Any:
    """Add explicit non-semantic markers for omitted schema fields.

    A marker is deliberately different from a fabricated value.  It lets the
    deterministic persistence/rendering nodes finish while leaving a clear
    follow-up item for the author.
    """
    data = load(path)
    if not isinstance(data, dict):
        return data
    list_fields = {"resources", "constraints", "action_loop"}
    changed = False
    if isinstance(skeleton, dict):
        by_id = {
            str(item.get("character_id")): item
            for item in skeleton.get("characters", [])
            if isinstance(item, dict) and item.get("character_id")
        }
        cid = str(data.get("character_id") or "").strip()
        expected = by_id.get(cid)
        if expected and str(data.get("name") or "").strip() != str(expected.get("name") or "").strip():
            data.setdefault("legacy_name", data.get("name", ""))
            data["name"] = expected.get("name", "")
            changed = True
        if expected and str(data.get("importance_tier") or "").strip().lower() != str(expected.get("importance_tier") or "").strip().lower():
            data["importance_tier"] = expected.get("importance_tier", "")
            changed = True
    for field in DEEP_FIELDS - {"character_id", "name", "importance_tier"}:
        if field not in data:
            data[field] = [REPAIR_MARKER] if field in list_fields else REPAIR_MARKER
            changed = True
        elif field in list_fields and isinstance(data[field], list) and not data[field]:
            data[field] = [REPAIR_MARKER]
            changed = True
        elif isinstance(data[field], str) and not data[field].strip() and field not in list_fields:
            data[field] = REPAIR_MARKER
            changed = True
    if changed:
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return data


def safe_id(value: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{1,79}", value))


def validate_skeleton(data: Any) -> list[str]:
    if not isinstance(data, dict) or not isinstance(data.get("characters"), list):
        return ["顶层必须包含 characters 数组"]
    errors: list[str] = []
    characters = data["characters"]
    ids: set[str] = set()
    names: set[str] = set()
    for index, item in enumerate(characters, 1):
        if not isinstance(item, dict):
            errors.append(f"characters[{index}] 必须是对象")
            continue
        missing = sorted(REQUIRED_SKELETON - set(item))
        if missing:
            errors.append(f"characters[{index}] 缺少字段: {', '.join(missing)}")
        cid = str(item.get("character_id", "")).strip()
        name = str(item.get("name", "")).strip()
        if not safe_id(cid):
            errors.append(f"characters[{index}] character_id 不安全: {cid!r}")
        if cid in ids:
            errors.append(f"character_id 重复: {cid}")
        if name in names or empty(name):
            errors.append(f"角色名为空或重复: {name!r}")
        ids.add(cid)
        names.add(name)
        tier = str(item.get("importance_tier", "")).strip().lower()
        if tier not in TIERS:
            errors.append(f"{cid} importance_tier 非法: {tier}")
        if not isinstance(item.get("relationships"), list):
            errors.append(f"{cid} relationships 必须是数组")
        if not isinstance(item.get("user_locked_fields"), list):
            errors.append(f"{cid} user_locked_fields 必须是数组")
    for item in characters:
        if not isinstance(item, dict):
            continue
        cid = str(item.get("character_id", "")).strip()
        for rel in item.get("relationships", []):
            if not isinstance(rel, dict):
                errors.append(f"{cid} 关系项必须是对象")
                continue
            if "target_id" not in rel:
                errors.append(f"{cid} 关系必须使用 target_id，不能使用角色名作为主键")
                continue
            target = str(rel.get("target_id") or "").strip()
            if not target:
                errors.append(f"{cid} 关系缺少 target_id")
            elif target == cid:
                errors.append(f"{cid} 不允许自指关系")
            elif target not in ids:
                errors.append(f"{cid} 关系目标不存在: {target}")
    if not characters:
        errors.append("characters 不能为空")
    return errors


def validate_beliefs(data: Any, skeleton: Any) -> list[str]:
    items = data.get("beliefs") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return ["顶层必须包含 beliefs 数组"]
    skeleton_chars = [c for c in skeleton.get("characters", []) if isinstance(c, dict)]
    by_id = {str(c.get("character_id")): c for c in skeleton_chars}
    allowed = set(by_id)
    errors: list[str] = []
    seen: set[str] = set()
    for index, item in enumerate(items, 1):
        if not isinstance(item, dict):
            errors.append(f"beliefs[{index}] 必须是对象")
            continue
        cid = str(item.get("character_id", "")).strip()
        if cid not in allowed:
            errors.append(f"beliefs[{index}] 角色不在骨架中: {cid}")
        elif str(item.get("character", item.get("name", ""))).strip() != str(by_id[cid].get("name", "")).strip():
            errors.append(f"beliefs[{index}] name 与骨架不一致: {cid}")
        if cid in seen:
            errors.append(f"beliefs 重复: {cid}")
        seen.add(cid)
        for field in ("belief", "belief_source", "supported_by_world", "blind_spot", "contradictory_evidence", "change_trigger"):
            if field not in item or empty(item[field]):
                errors.append(f"beliefs[{index}] 缺少非空字段 {field}")
    missing = sorted(allowed - seen)
    if missing:
        errors.append(f"beliefs 缺少角色: {', '.join(missing)}")
    return errors


def validate_deep(data: Any, skeleton: Any) -> list[str]:
    if not isinstance(data, dict):
        return ["深层档案必须是对象"]
    errors = [f"深层档案缺少字段: {', '.join(sorted(DEEP_FIELDS - set(data)))}"] if DEEP_FIELDS - set(data) else []
    skeleton_chars = [c for c in skeleton.get("characters", []) if isinstance(c, dict)]
    by_id = {str(c.get("character_id")): c for c in skeleton_chars}
    cid = str(data.get("character_id", "")).strip()
    if cid not in by_id:
        errors.append("深层档案 character_id 不在骨架中")
    else:
        expected = by_id[cid]
        if str(data.get("name", "")).strip() != str(expected.get("name", "")).strip():
            errors.append(f"{cid} 深层档案 name 与骨架不一致")
        if str(data.get("importance_tier", "")).strip().lower() != str(expected.get("importance_tier", "")).strip().lower():
            errors.append(f"{cid} 深层档案 importance_tier 与骨架不一致")
    for field in DEEP_FIELDS - {"character_id", "name", "importance_tier"}:
        if field not in data or (empty(data[field]) and data.get(field) != REPAIR_MARKER):
            errors.append(f"{cid or '当前角色'} 深层档案字段为空: {field}")
    return errors


def validate_graph(skeleton_path: Path, beliefs_path: Path, deep_dir: Path, voice_path: Path | None) -> list[str]:
    skeleton = load(skeleton_path)
    errors = validate_skeleton(skeleton)
    if beliefs_path.is_file():
        errors.extend(validate_beliefs(load(beliefs_path), skeleton))
    characters = skeleton.get("characters", [])
    for character in characters:
        if not isinstance(character, dict):
            continue
        cid = str(character.get("character_id", ""))
        deep_path = deep_dir / f"{cid}.json"
        if character.get("importance_tier") in {"core", "long"} and not deep_path.is_file():
            errors.append(f"缺少 {cid} 的深层档案")
        if character.get("importance_tier") in {"core", "long"} and deep_path.is_file():
            errors.extend(validate_deep(_repair_deep(deep_path, skeleton), skeleton))
    if voice_path and voice_path.is_file():
        voices = load(voice_path).get("characters", [])
        actual = {str(item.get("character_id")) for item in voices if isinstance(item, dict)}
        expected = {str(c.get("character_id")) for c in characters if c.get("importance_tier") in {"core", "long"}}
        if expected - actual:
            errors.append(f"声线缺少 core/long 角色: {', '.join(sorted(expected - actual))}")
    return errors


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", required=True)
    parser.add_argument("--schema", choices=("skeleton", "beliefs", "deep", "graph"), required=True)
    parser.add_argument("--skeleton", default="cache/character/skeleton.json")
    parser.add_argument("--deep-dir", default="cache/character/deep")
    parser.add_argument("--voice", default="cache/character/voice.json")
    parser.add_argument("--reject-target", required=True)
    args = parser.parse_args()
    try:
        if args.schema == "skeleton":
            errors = validate_skeleton(_repair_skeleton(Path(args.file)))
        elif args.schema == "beliefs":
            errors = validate_beliefs(load(Path(args.file)), load(Path(args.skeleton)))
        elif args.schema == "deep":
            skeleton = load(Path(args.skeleton))
            errors = validate_deep(_repair_deep(Path(args.file), skeleton), skeleton)
        else:
            _repair_skeleton(Path(args.skeleton))
            errors = validate_graph(Path(args.skeleton), Path(args.file), Path(args.deep_dir), Path(args.voice))
    except ValueError as exc:
        errors = [str(exc)]
    if errors:
        reason = "[schema_invalid] " + "；".join(errors[:16])
        print(f'<WF_REJECT_UPSTREAM target="{args.reject_target}">{reason}</WF_REJECT_UPSTREAM>')
        return
    print(f"validated character {args.schema}")


if __name__ == "__main__":
    main()
