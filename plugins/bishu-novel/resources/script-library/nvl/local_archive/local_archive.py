#!/usr/bin/env python3
"""Manage ZLaoliu Novel's file-only workspace archive.

The current workflow workspace is the single source of truth. This helper only
validates, combines, renders, and indexes files below that workspace; it never
opens a database or creates an external identifier.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path
from typing import Any


WORLD_BIBLE_PATH = "world/world_bible.json"
LEGACY_WORLD_DIMENSIONS = (
    "core_laws",
    "space_time",
    "society",
    "history_culture",
    "existence",
    "information",
)
INDEX_PATHS = {
    "hooks": "archive/hooks.json",
    "debts": "archive/debts.json",
}
ASSET_INDEX_PATH = "archive/assets.json"
ASSET_EVENTS_PATH = "archive/asset_events.json"
ASSET_ACTIVE_STATUSES = {"planned", "active", "dormant", "conflict", "pending"}
ASSET_TERMINAL_STATUSES = {"resolved", "spent", "depleted", "retired", "archived", "invalidated", "lost", "destroyed", "disbanded", "expired", "fulfilled", "violated"}
ASSET_TYPES = {
    "hook", "debt", "item", "ability", "resource", "knowledge", "location",
    "faction", "relationship", "promise", "risk", "rule",
}
ASSET_ACTIONS = {
    "register", "plant", "reveal", "use", "consume", "resolve", "fulfilled",
    "conflict", "update", "upgrade", "transfer", "retire", "archive",
    "invalidate", "lose", "destroy", "expire", "deplete",
}

# Logical roles are the stable contract between workflows. A book may map any
# role to a custom relative path in meta/file_roles.json; workflow definitions
# continue to use these canonical paths as compatibility aliases.
ROLE_DEFAULTS = {
    "world_bible": "world/world_bible.json",
    "world_foundation": "meta/world_foundation.md",
    "character_profiles": "meta/character_profiles.md",
    "character_voice": "meta/character_voice.md",
    "style_profile": "meta/style_profile.md",
    "story_rules": "meta/story_plan.md",
    "master_outline": "outline/master_outline.md",
    "volume_outline": "outline/volume_outline_v2.md",
    "near_outline": "outline/near_term_outline_v2.md",
    "chapter_outline": "story/{chapter}/chapter_outline.json",
    "chapter_outline_rendered": "story/{chapter}/chapter_outline.md",
    "narrative_assets": "archive/assets.json",
    "asset_events": "archive/asset_events.json",
    "hooks": "meta/hooks.md",
    "debts": "meta/debts.md",
    "chapter_fact_sheet": "story/{chapter}/chapter_fact_sheet.json",
    "next_chapter_constraints": "story/{chapter}/next_chapter_constraints.json",
}
ROLE_ALIASES = {
    "worldview_rendered": "world_foundation",
    "character_profiles_rendered": "character_profiles",
    "story_rules_rendered": "story_rules",
    "story_plan": "story_rules",
    "style": "style_profile",
    "style_guide": "style_profile",
    "volume_outline_rendered": "volume_outline",
    "near_outline_rendered": "near_outline",
    "narrative_hooks_rendered": "hooks",
    "narrative_debts_rendered": "debts",
}


def _workspace_path(raw_path: str) -> Path:
    path = Path(raw_path)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError(f"只允许工作区内相对路径: {raw_path}")
    workspace = Path.cwd().resolve()
    resolved = (workspace / path).resolve()
    if not resolved.is_relative_to(workspace):
        raise ValueError(f"路径不能离开工作区: {raw_path}")
    return resolved


def _split_paths(raw_paths: str) -> list[str]:
    return [item.strip() for item in raw_paths.split(",") if item.strip()]


def _role_mapping() -> dict[str, str]:
    """Read both supported file_roles.json shapes and normalize role names."""
    path = _workspace_path("meta/file_roles.json")
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"meta/file_roles.json 无法解析: {exc}") from exc
    raw = data.get("files", data.get("roles", data)) if isinstance(data, dict) else {}
    if not isinstance(raw, dict):
        raise ValueError("meta/file_roles.json 的 files/roles 必须是对象")
    result: dict[str, str] = {}
    for left, right in raw.items():
        left_text, right_text = str(left).strip(), str(right).strip()
        if not left_text or not right_text:
            continue
        left_role = ROLE_ALIASES.get(left_text, left_text)
        right_role = ROLE_ALIASES.get(right_text, right_text)
        if left_role in ROLE_DEFAULTS:
            result[left_role] = right_text.replace("\\", "/").lstrip("/")
        elif right_role in ROLE_DEFAULTS:
            result[right_role] = left_text.replace("\\", "/").lstrip("/")
    return result


def _role_path(role: str, chapter: str = "") -> str:
    normalized = ROLE_ALIASES.get(role, role)
    if normalized not in ROLE_DEFAULTS:
        raise ValueError(f"未知文件逻辑角色: {role}")
    custom = _role_mapping().get(normalized)
    raw = custom or ROLE_DEFAULTS[normalized]
    return raw.replace("{chapter}", chapter)


def _materialize_role_aliases(chapter: str = "") -> None:
    """Keep legacy workflow paths readable while custom paths remain canonical."""
    for role, canonical_template in ROLE_DEFAULTS.items():
        custom = _role_mapping().get(role)
        if not custom:
            continue
        custom_path = _workspace_path(custom.replace("{chapter}", chapter))
        canonical_path = _workspace_path(canonical_template.replace("{chapter}", chapter))
        if custom_path == canonical_path or not custom_path.is_file():
            continue
        canonical_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(custom_path, canonical_path)


def _persist_role_aliases(chapter: str = "") -> None:
    """Mirror canonical workflow outputs back to user-selected logical paths."""
    for role, canonical_template in ROLE_DEFAULTS.items():
        custom = _role_mapping().get(role)
        if not custom:
            continue
        canonical_path = _workspace_path(canonical_template.replace("{chapter}", chapter))
        custom_path = _workspace_path(custom.replace("{chapter}", chapter))
        if canonical_path == custom_path or not canonical_path.is_file():
            continue
        custom_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(canonical_path, custom_path)


def _require_roles(raw_roles: str, chapter: str = "") -> None:
    paths = [_role_path(item, chapter) for item in _split_paths(raw_roles)]
    _require_files(",".join(paths))


def _require_previous_chapter(previous: str) -> None:
    if not previous or int(previous) <= 0:
        return
    chapter = _normalize_chapter(previous)
    required = [
        f"story/{chapter}/chapter.md",
        f"story/{chapter}/world_state.md",
        f"story/{chapter}/world_events.md",
        f"story/{chapter}/character_state_long.md",
        f"story/{chapter}/character_minor.md",
        f"story/{chapter}/diff_world_resolved.json",
        f"story/{chapter}/diff_story_confirmed.json",
        f"story/{chapter}/diff_character.json",
        f"story/{chapter}/asset_reconciliation.json",
        f"story/{chapter}/asset_snapshot.json",
        f"story/{chapter}/post_hoc_receipt.json",
    ]
    _require_files(",".join(required))
    receipt = _read_json(f"story/{chapter}/post_hoc_receipt.json")
    if not isinstance(receipt, dict) or str(receipt.get("chapter")) != chapter:
        raise ValueError(f"第{chapter}章后验回执无效")
    if receipt.get("body_sha256") != _body_sha256(chapter):
        raise ValueError(f"第{chapter}章正文已变化，必须重新运行章节后验")
    for key, filename in (
        ("world_state_sha256", "world_state.json"),
        ("world_events_sha256", "world_events.json"),
        ("character_state_sha256", "character_state_long.json"),
        ("character_minor_sha256", "character_minor.json"),
        ("asset_snapshot_sha256", "asset_snapshot.json"),
    ):
        expected = str(receipt.get(key) or "")
        actual = _json_sha256(f"story/{chapter}/{filename}")
        if not expected or expected != actual:
            raise ValueError(f"第{chapter}章后验状态 {filename} 与回执不一致")
    for key, filename in (
        ("chapter_fact_sheet_sha256", "chapter_fact_sheet.json"),
        ("next_chapter_constraints_sha256", "next_chapter_constraints.json"),
    ):
        expected = str(receipt.get(key) or "")
        if expected:
            actual = _json_sha256(f"story/{chapter}/{filename}")
            if not expected or expected != actual:
                raise ValueError(f"第{chapter}章后验上下文 {filename} 与回执不一致")
    blocked = receipt.get("blocked", [])
    if blocked:
        raise ValueError(f"第{chapter}章后验存在阻断项，处理完成前不能生成下一章")


def _read_json(raw_path: str) -> Any:
    path = _workspace_path(raw_path)
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def _write_json(raw_path: str, value: Any) -> None:
    path = _workspace_path(raw_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    temporary.replace(path)


def _write_text(raw_path: str, value: str) -> None:
    path = _workspace_path(raw_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value.rstrip() + "\n", encoding="utf-8")


def _require_files(raw_paths: str) -> None:
    missing = []
    empty = []
    for raw_path in _split_paths(raw_paths):
        path = _workspace_path(raw_path)
        if not path.is_file():
            missing.append(raw_path)
        elif path.stat().st_size == 0:
            empty.append(raw_path)
    if missing:
        raise FileNotFoundError("缺少本地存档文件: " + ", ".join(missing))
    if empty:
        raise ValueError("本地存档文件为空: " + ", ".join(empty))


def _normalize_chapter(raw_chapter: str) -> str:
    if not re.fullmatch(r"\d{1,6}", raw_chapter):
        raise ValueError("章节号必须是 1-6 位数字")
    return f"{int(raw_chapter):04d}"


def _ensure_indexes() -> None:
    for raw_path in INDEX_PATHS.values():
        path = _workspace_path(raw_path)
        if not path.exists():
            _write_json(raw_path, [])
    _ensure_asset_store()


def _normalise_asset_type(value: Any) -> str:
    asset_type = str(value or "hook").strip().lower().replace("-", "_")
    return asset_type if asset_type in ASSET_TYPES else "rule"


def _asset_key(item: dict[str, Any]) -> str:
    asset_type = _normalise_asset_type(item.get("type"))
    subtype = str(item.get("subtype") or "").strip().lower()
    name = str(item.get("name") or item.get("title") or item.get("description") or "").strip().lower()
    name = re.sub(r"\s+", " ", name)
    return "|".join((asset_type, subtype, name))


def _next_asset_id(records: list[dict[str, Any]], asset_type: str) -> str:
    pattern = re.compile(rf"^asset_{re.escape(asset_type)}_(\d+)$")
    numbers = [
        int(match.group(1))
        for record in records
        if (match := pattern.match(str(record.get("id", ""))))
    ]
    return f"asset_{asset_type}_{max(numbers, default=0) + 1:04d}"


def _legacy_asset(item: dict[str, Any], asset_type: str) -> dict[str, Any]:
    legacy_id = str(item.get("id") or "").strip()
    description = str(item.get("description") or item.get("name") or "").strip()
    name = str(item.get("name") or description or legacy_id or "未命名资产").strip()
    return {
        "id": f"asset_{asset_type}_{legacy_id or 'legacy'}",
        "legacy_ids": [legacy_id] if legacy_id else [],
        "type": asset_type,
        "subtype": "legacy",
        "name": name,
        "description": description,
        "status": "active" if item.get("status") in {"open", "active"} else str(item.get("status") or "active"),
        "importance": "major" if asset_type in {"hook", "debt"} else "supporting",
        "scope": "book",
        "source": {"workflow": "legacy-index", "path": f"archive/{asset_type}s.json"},
        "planned": {"payoff_range": item.get("expected_payoff")},
        "actual": {"plant_chapter": item.get("chapter_created"), "payoff_chapter": None},
        "owner_ids": [],
        "related_asset_ids": [],
        "single_use": False,
        "uses_total": None,
        "uses_remaining": None,
        "last_updated_chapter": item.get("chapter_created"),
        "evidence": [],
        "version": 1,
        "user_locked_fields": [],
    }


def _ensure_asset_store() -> None:
    for raw_path in INDEX_PATHS.values():
        if not _workspace_path(raw_path).exists():
            _write_json(raw_path, [])
    assets_path = _workspace_path(ASSET_INDEX_PATH)
    events_path = _workspace_path(ASSET_EVENTS_PATH)
    if not assets_path.exists():
        _write_json(ASSET_INDEX_PATH, [])
    if not events_path.exists():
        _write_json(ASSET_EVENTS_PATH, [])

    assets = _read_json(ASSET_INDEX_PATH)
    events = _read_json(ASSET_EVENTS_PATH)
    if not isinstance(assets, list) or not isinstance(events, list):
        raise ValueError("叙事资产索引和事件日志必须是数组")
    if assets:
        return

    migrated: list[dict[str, Any]] = []
    for asset_type, raw_path in (("hook", INDEX_PATHS["hooks"]), ("debt", INDEX_PATHS["debts"])):
        legacy = _read_json(raw_path)
        if not isinstance(legacy, list):
            raise ValueError(f"{raw_path} 必须是数组")
        migrated.extend(_legacy_asset(item, asset_type) for item in legacy if isinstance(item, dict))
    if migrated:
        _write_json(ASSET_INDEX_PATH, migrated)


def _load_assets() -> list[dict[str, Any]]:
    _ensure_asset_store()
    assets = _read_json(ASSET_INDEX_PATH)
    if not isinstance(assets, list) or any(not isinstance(item, dict) for item in assets):
        raise ValueError(f"{ASSET_INDEX_PATH} 条目必须是对象数组")
    return assets


def _load_asset_events() -> list[dict[str, Any]]:
    _ensure_asset_store()
    events = _read_json(ASSET_EVENTS_PATH)
    if not isinstance(events, list) or any(not isinstance(item, dict) for item in events):
        raise ValueError(f"{ASSET_EVENTS_PATH} 必须是对象数组")
    return events


def _append_asset_event(events: list[dict[str, Any]], event: dict[str, Any]) -> bool:
    event_id = str(event.get("event_id") or "").strip()
    if not event_id:
        raw = json.dumps(event, ensure_ascii=False, sort_keys=True)
        event_id = "event_" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]
    if any(str(existing.get("event_id")) == event_id for existing in events):
        return False
    events.append({**event, "event_id": event_id})
    return True


def _asset_from_plan(item: dict[str, Any], chapter: str) -> dict[str, Any]:
    asset_type = _normalise_asset_type(item.get("type"))
    description = str(item.get("description") or item.get("summary") or "").strip()
    name = str(item.get("name") or item.get("title") or description or "未命名资产").strip()
    planned = item.get("planned") if isinstance(item.get("planned"), dict) else {}
    if item.get("plant_range") and "plant_range" not in planned:
        planned["plant_range"] = item["plant_range"]
    if item.get("payoff_range") and "payoff_range" not in planned:
        planned["payoff_range"] = item["payoff_range"]
    uses_total = item.get("uses_total")
    uses_remaining = item.get("uses_remaining", uses_total)
    if uses_total is not None and (isinstance(uses_total, bool) or not isinstance(uses_total, int) or uses_total < 0):
        raise ValueError(f"资产 {name} 的 uses_total 必须是非负整数")
    if uses_remaining is not None and (isinstance(uses_remaining, bool) or not isinstance(uses_remaining, int) or uses_remaining < 0):
        raise ValueError(f"资产 {name} 的 uses_remaining 必须是非负整数")
    if uses_total is not None and uses_remaining is not None and uses_remaining > uses_total:
        raise ValueError(f"资产 {name} 的 uses_remaining 不能大于 uses_total")
    single_use = bool(item.get("single_use", False))
    if single_use and uses_total not in (None, 1):
        raise ValueError(f"一次性资产 {name} 的 uses_total 必须为空或 1")
    if single_use and uses_remaining not in (None, 0, 1):
        raise ValueError(f"一次性资产 {name} 的 uses_remaining 必须是 0 或 1")
    return {
        "type": asset_type,
        "subtype": str(item.get("subtype") or "").strip(),
        "name": name,
        "description": description,
        "status": "planned",
        "importance": str(item.get("importance") or "supporting"),
        "scope": str(item.get("scope") or "chapter"),
        "source": item.get("source") if isinstance(item.get("source"), dict) else {"workflow": "narrative-assets", "chapter": chapter},
        "planned": planned,
        "actual": {"plant_chapter": None, "payoff_chapter": None},
        "owner_ids": item.get("owner_ids") if isinstance(item.get("owner_ids"), list) else [],
        "related_asset_ids": item.get("related_asset_ids") if isinstance(item.get("related_asset_ids"), list) else [],
        "single_use": single_use,
        "uses_total": uses_total,
        "uses_remaining": uses_remaining,
        "last_updated_chapter": chapter,
        "evidence": [],
        "version": 1,
        "user_locked_fields": item.get("user_locked_fields") if isinstance(item.get("user_locked_fields"), list) else [],
    }


def _resolve_asset_id(item: dict[str, Any], records: list[dict[str, Any]], aliases: dict[str, str]) -> str:
    explicit = str(item.get("asset_id") or item.get("id") or "").strip()
    if explicit in aliases:
        return aliases[explicit]
    if explicit and any(str(record.get("id")) == explicit for record in records):
        return explicit
    name = str(item.get("name") or item.get("title") or "").strip()
    if name in aliases:
        return aliases[name]
    key = _asset_key(item)
    for record in records:
        if _asset_key(record) == key and key != "|||":
            return str(record["id"])
    return ""


def _asset_aliases(records: list[dict[str, Any]]) -> dict[str, str]:
    """Build a stable lookup table for current IDs, migrated IDs and names."""
    aliases: dict[str, str] = {}
    for record in records:
        asset_id = str(record.get("id") or "").strip()
        if not asset_id:
            continue
        legacy_ids = record.get("legacy_ids")
        if not isinstance(legacy_ids, list):
            legacy_ids = [legacy_ids] if legacy_ids not in (None, "") else []
        for alias in [asset_id, *legacy_ids, record.get("name")]:
            alias_text = str(alias or "").strip()
            if alias_text:
                aliases.setdefault(alias_text, asset_id)
    return aliases


def _merge_asset_plan(source_path: str, chapter: str) -> int:
    source = _read_json(source_path)
    if not isinstance(source, dict):
        raise ValueError(f"{source_path} 必须是 JSON 对象")
    plan = source.get("asset_plan") if isinstance(source.get("asset_plan"), dict) else source
    registrations = plan.get("registrations") or plan.get("assets") or plan.get("new_assets") or []
    actions = plan.get("actions") or plan.get("asset_actions") or []
    if not isinstance(registrations, list) or not isinstance(actions, list):
        raise ValueError("资产计划的 registrations 和 actions 必须是数组")

    records = _load_assets()
    events = _load_asset_events()
    aliases = _asset_aliases(records)
    added = 0
    for item in registrations:
        if not isinstance(item, dict):
            raise ValueError("资产注册项必须是对象")
        candidate = _asset_from_plan(item, chapter)
        existing_id = _resolve_asset_id(item, records, aliases)
        if existing_id:
            record = next(record for record in records if str(record.get("id")) == existing_id)
            aliases[str(item.get("id") or item.get("asset_id") or record["name"])] = existing_id
            record_changed = False
            # A planning rerun must never restore runtime state such as the
            # remaining count after post-hoc has already consumed it.
            for key in ("description", "importance", "scope", "planned", "owner_ids", "related_asset_ids"):
                if candidate.get(key) not in (None, "", [], {}) and record.get(key) != candidate[key]:
                    record[key] = candidate[key]
                    record_changed = True
            if record.get("uses_total") is None and candidate.get("uses_total") is not None:
                record["uses_total"] = candidate["uses_total"]
                record_changed = True
            if "single_use" not in record and candidate.get("single_use"):
                record["single_use"] = True
                record_changed = True
            if record_changed:
                record["last_updated_chapter"] = chapter
                record["version"] = int(record.get("version") or 1) + 1
            continue
        explicit = str(item.get("id") or item.get("asset_id") or "").strip()
        asset_id = explicit if explicit.startswith("asset_") else _next_asset_id(records, candidate["type"])
        candidate["id"] = asset_id
        candidate["legacy_ids"] = [explicit] if explicit and explicit != asset_id else []
        records.append(candidate)
        aliases[explicit or candidate["name"]] = asset_id
        added += 1
        _append_asset_event(events, {"event_id": f"plan:{chapter}:register:{asset_id}", "asset_id": asset_id, "chapter": chapter, "action": "register", "phase": "planning", "before": None, "after": {"status": "planned"}, "source": source_path, "confidence": "planned"})

    resolved_actions = []
    planned_consumptions: set[str] = set()
    for index, action in enumerate(actions, 1):
        if not isinstance(action, dict):
            raise ValueError("资产动作必须是对象")
        action_name = str(action.get("action") or "").strip().lower()
        if action_name not in ASSET_ACTIONS:
            raise ValueError(f"资产动作 {index} 不受支持：{action_name or '空'}")
        resolved_id = _resolve_asset_id(action, records, aliases)
        if not resolved_id:
            raise ValueError(f"资产动作引用不存在的资产：{action.get('asset_id') or action.get('id') or action.get('name')}")
        if action_name in {"use", "consume"}:
            raw_count = action.get("count", 1)
            if isinstance(raw_count, bool) or not isinstance(raw_count, int) or raw_count <= 0:
                raise ValueError(f"资产 {resolved_id} 的 {action_name} count 必须是正整数")
            if resolved_id in planned_consumptions:
                raise ValueError(f"本章资产 {resolved_id} 重复消耗；请合并 count")
            planned_consumptions.add(resolved_id)
        resolved = {**action, "asset_id": resolved_id}
        resolved_actions.append(resolved)
        _append_asset_event(events, {"event_id": f"plan:{chapter}:action:{resolved_id}:{index}", "asset_id": resolved_id, "chapter": chapter, "action": str(action.get("action") or "plan"), "phase": "planning", "before": None, "after": resolved, "source": source_path, "confidence": "planned"})
    plan["actions"] = resolved_actions
    if "asset_plan" in source:
        source["asset_plan"] = plan
    else:
        source = {"asset_plan": plan}
    _write_json(source_path, source)
    _write_json(ASSET_INDEX_PATH, records)
    _write_json(ASSET_EVENTS_PATH, events)
    _render_asset_snapshots(chapter)
    return added + len(resolved_actions)


def _merge_index(index_name: str, source_path: str) -> int:
    if not source_path:
        return 0
    source = _read_json(source_path)
    if not isinstance(source, list):
        raise ValueError(f"{source_path} 必须是数组")

    target_path = INDEX_PATHS[index_name]
    current = _read_json(target_path)
    if not isinstance(current, list):
        raise ValueError(f"{target_path} 必须是数组")

    by_id: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for item in current + source:
        if not isinstance(item, dict):
            raise ValueError(f"{index_name} 条目必须是对象")
        item_id = str(item.get("id", "")).strip()
        if not item_id:
            raise ValueError(f"{index_name} 条目缺少 id")
        if item_id not in by_id:
            order.append(item_id)
        by_id[item_id] = {**by_id.get(item_id, {}), **item}

    _write_json(target_path, [by_id[item_id] for item_id in order])
    return len(source)


def _build_world_cache() -> None:
    path = _workspace_path(WORLD_BIBLE_PATH)
    if path.is_file():
        data = _read_json(WORLD_BIBLE_PATH)
        if not isinstance(data, dict) or not isinstance(data.get("world_bible"), dict):
            raise ValueError(f"{WORLD_BIBLE_PATH} 缺少 world_bible 对象")
        _write_json("cache/sync/world.json", data["world_bible"])
        return

    # 旧书仍可读取六维存档；新 build 永远以 world_bible 为权威。
    combined: dict[str, Any] = {}
    missing = []
    for dimension in LEGACY_WORLD_DIMENSIONS:
        raw_path = f"world/{dimension}.json"
        if not _workspace_path(raw_path).is_file():
            missing.append(raw_path)
            continue
        data = _read_json(raw_path)
        combined[dimension] = data.get(dimension, data) if isinstance(data, dict) else data
    if missing:
        raise FileNotFoundError("世界观存档不完整: " + ", ".join(missing))
    _write_json("cache/sync/world.json", combined)


def _named_items(value: Any, key: str) -> dict[str, dict[str, Any]]:
    if not isinstance(value, dict):
        return {}
    items = value.get(key, [])
    if not isinstance(items, list):
        return {}
    result = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or item.get("character") or "").strip()
        item_id = str(item.get("character_id") or "").strip()
        if name:
            result[name] = item
        if item_id:
            result[item_id] = item
    return result


def _build_character_cache() -> None:
    skeleton = _read_json("cache/character/skeleton.json")
    if not isinstance(skeleton, dict) or not isinstance(
        skeleton.get("characters"), list
    ):
        raise ValueError("cache/character/skeleton.json 缺少 characters 数组")

    beliefs_path = _workspace_path("cache/character/beliefs.json")
    voice_path = _workspace_path("cache/character/voice.json")
    belief_data = _read_json("cache/character/beliefs.json") if beliefs_path.is_file() else {}
    beliefs = _named_items(belief_data, "beliefs")
    beliefs_by_id = {
        str(item.get("character_id")): item
        for item in belief_data.get("beliefs", [])
        if isinstance(item, dict) and item.get("character_id")
    } if isinstance(belief_data, dict) else {}
    voices = (
        _named_items(_read_json("cache/character/voice.json"), "characters")
        if voice_path.is_file()
        else {}
    )

    characters = []
    for base in skeleton["characters"]:
        if not isinstance(base, dict):
            continue
        name = str(base.get("name", "")).strip()
        character_id = str(base.get("character_id", "")).strip()
        if not name or not character_id:
            continue
        # Stable IDs are authoritative. Read legacy name-based files only as a migration fallback.
        deep_path = _workspace_path(f"cache/character/deep/{character_id}.json")
        legacy_path = _workspace_path(f"cache/character/{name}_deep.json")
        if deep_path.is_file():
            deep = _read_json(f"cache/character/deep/{character_id}.json")
        elif legacy_path.is_file():
            deep = _read_json(f"cache/character/{name}_deep.json")
        else:
            deep = {}
        characters.append(
            {
                **base,
                "belief": beliefs_by_id.get(character_id, beliefs.get(name, {})),
                "deep": deep,
                "voice": voices.get(character_id, voices.get(name, {})),
            }
        )
    if not characters:
        raise ValueError("角色本地存档中没有有效角色")
    _write_json("cache/sync/characters.json", {"characters": characters})


def _render_near_term_context() -> None:
    source_candidates = (
        "cache/near_outline/near_outline.json",
        "cache/no/near_term.json",
    )
    source_path = next(
        (_workspace_path(path) for path in source_candidates if _workspace_path(path).is_file()),
        None,
    )
    if source_path is not None:
        data = _read_json(source_path.relative_to(_workspace_path(".")).as_posix())
        if isinstance(data, dict) and isinstance(data.get("near_outline"), dict):
            data = data["near_outline"]
            chapters = []
            for phase in data.get("phases", []):
                if not isinstance(phase, dict):
                    continue
                chapters.extend(phase.get("events", []))
        else:
            chapters = data.get("chapters", []) if isinstance(data, dict) else []
        lines = ["# 近期大纲（世界引擎摘录）", ""]
        for chapter in chapters:
            if not isinstance(chapter, dict):
                continue
            number = chapter.get("number", chapter.get("chapter", "?"))
            summary = chapter.get("summary") or chapter.get("result") or chapter.get("goal", "")
            time_advance = chapter.get("time_advance") or chapter.get("time", "")
            lines.extend(
                [
                    f"## 第{number}章 · {chapter.get('title', chapter.get('name', ''))}",
                    f"- 情节摘要：{summary}",
                    f"- 世界时间推进：{time_advance}",
                    "",
                ]
            )
        _write_text("cache/sync/near_term_we.md", "\n".join(lines))
        return

    for outline_name in ("outline/near_term_outline_v2.md", "outline/near_term_outline.md"):
        outline_path = _workspace_path(outline_name)
        if outline_path.is_file():
            _write_text(
                "cache/sync/near_term_we.md",
                outline_path.read_text(encoding="utf-8"),
            )
            return

    # Never leave a stale context file after a plan has been removed or renamed.
    _write_text("cache/sync/near_term_we.md", "# 近期大纲（世界引擎摘录）\n\n（暂无近期大纲）")


def _title(raw_path: str) -> str:
    stem = Path(raw_path).stem.replace("_", " ")
    return stem.strip().title() or "存档"


def _render_scalar(value: Any) -> str:
    if value is None or value == "":
        return "（空）"
    if isinstance(value, bool):
        return "是" if value else "否"
    return str(value)


def _render_value(value: Any, level: int = 2) -> list[str]:
    lines: list[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            label = str(key).replace("_", " ")
            if isinstance(child, (dict, list)):
                lines.extend([f"{'#' * min(level, 6)} {label}", ""])
                lines.extend(_render_value(child, level + 1))
            else:
                lines.append(f"- {label}：{_render_scalar(child)}")
        return lines
    if isinstance(value, list):
        if not value:
            return ["（无）"]
        for index, child in enumerate(value, start=1):
            if isinstance(child, dict):
                label = child.get("name") or child.get("title") or child.get("id")
                lines.extend(
                    [
                        f"{'#' * min(level, 6)} {label or f'条目 {index}'}",
                        "",
                    ]
                )
                lines.extend(_render_value(child, level + 1))
            else:
                lines.append(f"- {_render_scalar(child)}")
        return lines
    return [_render_scalar(value)]


def _render_document(raw_path: str, value: Any) -> str:
    if Path(raw_path).name == "body.json" and isinstance(value, dict):
        return str(value.get("body", "")).rstrip() + "\n"
    lines = [f"# {_title(raw_path)}", ""]
    lines.extend(_render_value(value))
    return "\n".join(lines).rstrip() + "\n"


def _render_files(inputs: str, outputs: str) -> int:
    input_paths = _split_paths(inputs)
    output_paths = _split_paths(outputs)
    if len(input_paths) != len(output_paths):
        raise ValueError("--inputs 与 --outputs 数量必须一致")
    for input_path, output_path in zip(input_paths, output_paths, strict=True):
        data = _read_json(input_path)
        _write_text(output_path, _render_document(input_path, data))
    return len(input_paths)


def _render_indexes() -> None:
    _render_files(
        "archive/hooks.json,archive/debts.json",
        "meta/hooks.md,meta/debts.md",
    )


def _asset_markdown(records: list[dict[str, Any]], title: str) -> str:
    lines = [f"# {title}", ""]
    if not records:
        return "\n".join(lines + ["（暂无）", ""])
    grouped: dict[str, list[dict[str, Any]]] = {}
    for record in records:
        grouped.setdefault(str(record.get("type") or "rule"), []).append(record)
    type_labels = {
        "hook": "伏笔与钩子", "debt": "叙事债务", "item": "物品与道具", "ability": "能力与技能",
        "resource": "资源", "knowledge": "信息与秘密", "location": "关键地点", "faction": "势力",
        "relationship": "关系", "promise": "读者承诺", "risk": "风险", "rule": "规则与限制",
    }
    for asset_type, items in grouped.items():
        lines.extend([f"## {type_labels.get(asset_type, asset_type)}", ""])
        for index, record in enumerate(items, 1):
            lines.extend([f"### {record.get('name') or f'资产 {index}'}", ""])
            for key, value in record.items():
                if key in {"name", "type"} or isinstance(value, (dict, list)):
                    continue
                lines.append(f"- {key}：{_render_scalar(value)}")
            for key in ("description", "planned", "actual", "owner_ids", "related_asset_ids", "evidence"):
                value = record.get(key)
                if value in (None, "", [], {}):
                    continue
                lines.extend([f"#### {key}", ""])
                lines.extend(_render_value(value, 5))
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _render_asset_snapshots(chapter: str = "") -> None:
    records = _load_assets()
    _write_text("meta/narrative_assets.md", _asset_markdown(records, "叙事资产总表"))
    active = [record for record in records if str(record.get("status")) in ASSET_ACTIVE_STATUSES]
    _write_text("meta/active_assets.md", _asset_markdown(active, "当前活跃叙事资产"))
    if not chapter:
        return
    plan_path = _workspace_path(f"story/{chapter}/asset_plan.json")
    action_lines: list[str] = []
    if plan_path.is_file():
        plan_data = _read_json(f"story/{chapter}/asset_plan.json")
        plan = plan_data.get("asset_plan", plan_data) if isinstance(plan_data, dict) else {}
        for action in plan.get("actions", []) if isinstance(plan, dict) else []:
            if not isinstance(action, dict):
                continue
            asset_id = str(action.get("asset_id") or "").strip()
            action_lines.append(f"- {action.get('action', 'plan')}：{asset_id or action.get('name', '未命名资产')}：{action.get('reason') or action.get('expected_result') or ''}")
    brief = ["# 本章叙事资产上下文", "", "## 当前活跃资产", ""]
    brief.extend(_asset_markdown(active, "当前活跃资产").splitlines()[2:])
    brief.extend(["## 本章计划动作", ""])
    brief.extend(action_lines or ["（本章暂无已登记动作）"])
    _write_text("meta/chapter_asset_brief.md", "\n".join(brief))
    _write_json(f"story/{chapter}/asset_snapshot.json", records)
    _write_text(f"story/{chapter}/asset_snapshot.md", _asset_markdown(records, f"第{chapter}章结束时的叙事资产快照"))


def _apply_asset_changes(changes: list[Any], chapter: str, source: str) -> int:
    records = _load_assets()
    events = _load_asset_events()
    changed = 0
    by_id = {str(record.get("id")): record for record in records}
    aliases = _asset_aliases(records)
    for index, change in enumerate(changes, 1):
        if not isinstance(change, dict):
            continue
        asset_id = _resolve_asset_id(change, records, aliases)
        if not asset_id:
            candidate = _asset_from_plan(change, chapter)
            asset_id = _next_asset_id(records, candidate["type"])
            candidate["id"] = asset_id
            candidate["status"] = "active"
            candidate["scope"] = str(change.get("scope") or "chapter")
            records.append(candidate)
            by_id[asset_id] = candidate
            aliases[asset_id] = asset_id
            aliases[candidate["name"]] = asset_id
        record = by_id.get(asset_id)
        if record is None:
            continue
        action = str(change.get("action") or change.get("event") or "update").strip().lower()
        if action not in ASSET_ACTIONS:
            raise ValueError(f"后验资产动作不受支持：{action or '空'}")
        event_id = str(change.get("event_id") or f"fact:{chapter}:{asset_id}:{action}:{index}")
        if any(str(existing.get("event_id")) == event_id for existing in events):
            continue
        before = json.loads(json.dumps(record, ensure_ascii=False))
        patch = change.get("patch") if isinstance(change.get("patch"), dict) else change.get("state")
        if isinstance(patch, dict):
            for key, value in patch.items():
                if key not in {"id", "asset_id", "version", "history"}:
                    record[key] = value
        for key in ("description", "owner_ids", "related_asset_ids", "uses_total", "uses_remaining", "cooldown", "location", "holder_id"):
            if key in change:
                record[key] = change[key]
        uses_total = record.get("uses_total")
        uses_remaining = record.get("uses_remaining")
        if uses_total is not None and (isinstance(uses_total, bool) or not isinstance(uses_total, int) or uses_total < 0):
            raise ValueError(f"资产 {asset_id} 的 uses_total 必须是非负整数")
        if uses_remaining is not None and (isinstance(uses_remaining, bool) or not isinstance(uses_remaining, int) or uses_remaining < 0):
            raise ValueError(f"资产 {asset_id} 的 uses_remaining 必须是非负整数")
        if uses_total is not None and uses_remaining is not None and uses_remaining > uses_total:
            raise ValueError(f"资产 {asset_id} 的 uses_remaining 不能大于 uses_total")
        if action in {"plant", "reveal", "register"} and record.get("status") == "planned":
            record["status"] = "active"
            record.setdefault("actual", {})["plant_chapter"] = chapter
        elif action in {"resolve", "fulfilled"}:
            record["status"] = "resolved" if record.get("type") not in {"promise"} else "fulfilled"
            record.setdefault("actual", {})["payoff_chapter"] = chapter
        elif action in {"use", "consume"}:
            raw_count = change.get("count", 1)
            if isinstance(raw_count, bool) or not isinstance(raw_count, int) or raw_count <= 0:
                raise ValueError(f"资产 {asset_id} 的 {action} count 必须是正整数")
            if str(record.get("status") or "") in ASSET_TERMINAL_STATUSES:
                raise ValueError(f"资产 {asset_id} 已处于终态 {record.get('status')}，不能再次 {action}")
            remaining = record.get("uses_remaining")
            if record.get("single_use"):
                if raw_count != 1:
                    raise ValueError(f"一次性资产 {asset_id} 的 {action} count 必须为 1")
                record["status"] = "spent"
                record["uses_remaining"] = 0
            elif isinstance(remaining, int):
                if remaining < 0 or raw_count > remaining:
                    raise ValueError(f"资产 {asset_id} 的剩余次数不足，不能执行 {action} {raw_count} 次")
                record["uses_remaining"] = remaining - raw_count
                if record["uses_remaining"] == 0:
                    record["status"] = "depleted"
        elif action in ASSET_TERMINAL_STATUSES:
            record["status"] = action
        elif action in {"retire", "archive", "invalidate", "lose", "destroy", "expire", "deplete"}:
            record["status"] = {
                "retire": "retired", "archive": "archived", "invalidate": "invalidated",
                "lose": "lost", "destroy": "destroyed", "expire": "expired", "deplete": "depleted",
            }[action]
        elif action == "conflict":
            record["status"] = "conflict"
        # Status is derived from the action above. Do not let an Agent bypass
        # terminal-state and usage-count rules by sending an arbitrary status.
        requested_status = str(change.get("status") or "").strip()
        if requested_status and requested_status != str(record.get("status") or ""):
            raise ValueError(
                f"资产 {asset_id} 的 status 必须由 action 推导，不能直接覆盖为 {requested_status}"
            )
        record["last_updated_chapter"] = chapter
        record["version"] = int(record.get("version") or 1) + 1
        evidence = change.get("evidence")
        if evidence:
            record.setdefault("evidence", []).append({"chapter": chapter, "detail": evidence, "source": source})
        after = json.loads(json.dumps(record, ensure_ascii=False))
        _append_asset_event(events, {"event_id": event_id, "asset_id": asset_id, "chapter": chapter, "action": action, "phase": "post-hoc", "before": before, "after": after, "evidence": evidence, "source": source, "confidence": change.get("confidence", "confirmed")})
        changed += 1
    _write_json(ASSET_INDEX_PATH, records)
    _write_json(ASSET_EVENTS_PATH, events)
    _render_asset_snapshots(chapter)
    return changed


def _prepare(args: argparse.Namespace) -> None:
    _materialize_role_aliases(args.chapter)
    if args.require:
        _require_files(args.require)
    if args.require_roles:
        _require_roles(args.require_roles, args.chapter)
    if args.previous_chapter:
        _require_previous_chapter(args.previous_chapter)
    _ensure_indexes()
    _render_indexes()
    _render_asset_snapshots(args.chapter)
    if args.context:
        _build_world_cache()
        _build_character_cache()
        _render_near_term_context()


def _checkpoint(args: argparse.Namespace) -> None:
    if args.files:
        _require_files(args.files)
    changed = False
    if args.merge_hooks:
        _ensure_indexes()
        _merge_index("hooks", args.merge_hooks)
        changed = True
    if args.merge_debts:
        _ensure_indexes()
        _merge_index("debts", args.merge_debts)
        changed = True
    if args.merge_assets:
        if not args.chapter:
            raise ValueError("--merge-assets 必须同时提供 --chapter")
        _ensure_indexes()
        _merge_asset_plan(args.merge_assets, _normalize_chapter(args.chapter))
        changed = True
    if changed:
        _render_indexes()
        _render_asset_snapshots(args.chapter)
    _persist_role_aliases(args.chapter)


def _optional_json(raw_path: str, fallback: Any) -> Any:
    path = _workspace_path(raw_path)
    if not path.is_file() or path.stat().st_size == 0:
        return fallback
    try:
        return _read_json(raw_path)
    except (OSError, json.JSONDecodeError):
        return fallback


def _body_sha256(chapter: str) -> str:
    path = _workspace_path(f"story/{chapter}/chapter.md")
    if not path.is_file():
        return ""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _json_sha256(raw_path: str) -> str:
    value = _optional_json(raw_path, None)
    if value is None:
        return ""
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def _previous_chapter(chapter: str) -> str:
    """Return the zero-padded previous chapter, or an empty value for the first."""
    try:
        number = int(str(chapter))
    except (TypeError, ValueError):
        return ""
    return _normalize_chapter(str(number - 1)) if number > 1 else ""


def _chapter_snapshot(chapter: str, filename: str, fallback: Any) -> Any:
    """Read a completed chapter snapshot before falling back to runtime cache."""
    previous = _previous_chapter(chapter)
    runtime = _optional_json(fallback if isinstance(fallback, str) else "", None)
    if previous:
        path = f"story/{previous}/{filename}"
        base = _optional_json(path, None)
        if base is not None and runtime is not None:
            if isinstance(base, dict) and isinstance(runtime, dict):
                merged = json.loads(json.dumps(base, ensure_ascii=False))
                historical = {"resolved_facts", "pending_facts", "conflicts", "post_hoc_events", "pending_events"}
                for key, value in runtime.items():
                    if key not in historical:
                        merged[key] = value
                return merged
            if isinstance(base, list) and isinstance(runtime, list):
                merged = json.loads(json.dumps(base, ensure_ascii=False))
                by_identity = {}
                for item in merged:
                    if isinstance(item, dict):
                        identity = str(item.get("character_id") or item.get("id") or item.get("character") or item.get("name") or "")
                        if identity:
                            by_identity[identity] = item
                for item in runtime:
                    if not isinstance(item, dict):
                        continue
                    identity = str(item.get("character_id") or item.get("id") or item.get("character") or item.get("name") or "")
                    if not identity or identity not in by_identity:
                        merged.append(item)
                        if identity:
                            by_identity[identity] = merged[-1]
                        continue
                    target = by_identity[identity]
                    preserved = {
                        key: list(target.get(key, []))
                        for key in ("post_hoc_evidence", "relationship_changes")
                        if isinstance(target.get(key), list)
                    }
                    target.update(item)
                    for key, records in preserved.items():
                        current = target.setdefault(key, [])
                        for record in records:
                            if record not in current:
                                current.append(record)
                return merged
        if base is not None:
            return base
    if runtime is not None:
        return runtime
    return fallback if not isinstance(fallback, str) else {}


def _same_evidence(left: Any, right: Any) -> bool:
    return json.dumps(left, ensure_ascii=False, sort_keys=True) == json.dumps(right, ensure_ascii=False, sort_keys=True)


def _merge_world_post_hoc(chapter: str, arbiter: dict[str, Any]) -> tuple[str, str]:
    """Commit only adjudicated world facts; preserve the engine's state shape."""
    state = _chapter_snapshot(chapter, "world_state.json", "cache/we/world_state.json")
    events = _chapter_snapshot(chapter, "world_events.json", "cache/we/world_events.json")
    if not isinstance(state, dict):
        state = {}
    if not isinstance(events, dict):
        events = {}
    rulings = arbiter.get("world_rulings", {})
    entries = rulings.get("entries", []) if isinstance(rulings, dict) else []
    adopted, pending, conflicts = [], [], []
    current_adopted, current_pending, current_conflicts = [], [], []
    for key, target in (("resolved_facts", adopted), ("pending_facts", pending), ("conflicts", conflicts)):
        existing = state.get(key, [])
        if isinstance(existing, list):
            target.extend(item for item in existing if isinstance(item, dict) and str(item.get("chapter")) != chapter)
    for entry in entries if isinstance(entries, list) else []:
        if not isinstance(entry, dict):
            continue
        verdict = str(entry.get("verdict") or "pending").strip().lower()
        item = {**entry, "chapter": chapter, "source": "post-hoc"}
        if verdict == "adopt":
            adopted.append(item)
            current_adopted.append(item)
        elif verdict == "conflict":
            conflicts.append(item)
            current_conflicts.append(item)
        else:
            pending.append(item)
            current_pending.append(item)
    state["chapter"] = chapter
    state["resolved_facts"] = adopted
    state["pending_facts"] = pending
    state["conflicts"] = conflicts
    state["updated_by"] = "post-hoc"
    events["chapter"] = chapter
    for key, values in (("post_hoc_events", current_adopted), ("pending_events", current_pending), ("conflicts", current_conflicts)):
        existing = events.get(key, [])
        if isinstance(existing, list):
            values = [item for item in existing if not (isinstance(item, dict) and str(item.get("chapter")) == chapter)] + values
        events[key] = values
    events["updated_by"] = "post-hoc"
    _write_json(f"story/{chapter}/world_state.json", state)
    _write_json(f"story/{chapter}/world_events.json", events)
    _write_text(f"story/{chapter}/world_state.md", _render_document(f"story/{chapter}/world_state.json", state))
    _write_text(f"story/{chapter}/world_events.md", _render_document(f"story/{chapter}/world_events.json", events))
    return (
        hashlib.sha256(json.dumps(state, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest(),
        hashlib.sha256(json.dumps(events, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest(),
    )


def _merge_character_post_hoc(chapter: str, observer: dict[str, Any]) -> tuple[str, str]:
    """Apply observed deltas to snapshots without allowing arbitrary profile replacement."""
    states = _chapter_snapshot(chapter, "character_state_long.json", "cache/cm/character_states.json")
    minors = _chapter_snapshot(chapter, "character_minor.json", "cache/cm/minor_characters.json")
    if not isinstance(states, list):
        states = []
    if not isinstance(minors, list):
        minors = []
    diff = observer.get("character_diff", {})
    changes = diff.get("state_changes", []) if isinstance(diff, dict) else []
    relationships = diff.get("relationship_changes", []) if isinstance(diff, dict) else []
    by_name = {}
    for item in states + minors:
        if isinstance(item, dict):
            for key in ("character", "character_id", "name", "id"):
                value = str(item.get(key) or "").strip()
                if value:
                    by_name[value] = item
    allowed_fields = {
        "position", "当前位置", "location", "身体状态", "body_state", "social_status",
        "社会处境", "current_goal", "当前目标", "current_limitations", "当前限制",
        "emotion_baseline", "情绪基线", "held_items", "持有物", "status",
    }
    for change in changes if isinstance(changes, list) else []:
        if not isinstance(change, dict):
            continue
        character = str(change.get("character") or change.get("character_id") or change.get("name") or "").strip()
        field = str(change.get("field") or "").strip()
        target = by_name.get(character)
        if not target or field not in allowed_fields:
            continue
        new_value = change.get("to", change.get("value", ""))
        target[field] = new_value
        evidence = {"chapter": chapter, "field": field, "value": new_value, "evidence": change.get("evidence", "")}
        records = target.setdefault("post_hoc_evidence", [])
        if not any(isinstance(item, dict) and _same_evidence(item, evidence) for item in records):
            records.append(evidence)
    for relation in relationships if isinstance(relationships, list) else []:
        if not isinstance(relation, dict):
            continue
        pair = str(relation.get("pair") or "").strip()
        if not pair:
            continue
        left = pair.split("→", 1)[0].strip()
        target = by_name.get(left)
        if target is not None:
            change_record = {
                "chapter": chapter,
                "pair": pair,
                "change": relation.get("change", ""),
                "evidence": relation.get("evidence", ""),
            }
            records = target.setdefault("relationship_changes", [])
            if not any(isinstance(item, dict) and _same_evidence(item, change_record) for item in records):
                records.append(change_record)
    for item in states + minors:
        if isinstance(item, dict):
            item["last_updated_chapter"] = chapter
    _write_json(f"story/{chapter}/character_state_long.json", states)
    _write_json(f"story/{chapter}/character_minor.json", minors)
    _write_text(f"story/{chapter}/character_state_long.md", _render_document(f"story/{chapter}/character_state_long.json", states))
    _write_text(f"story/{chapter}/character_minor.md", _render_document(f"story/{chapter}/character_minor.json", minors))
    _persist_role_aliases(chapter)
    return (
        hashlib.sha256(json.dumps(states, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest(),
        hashlib.sha256(json.dumps(minors, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest(),
    )


def _write_chapter_context(chapter: str, observer: dict[str, Any], arbiter: dict[str, Any]) -> tuple[str, str]:
    """Write a compact, evidence-backed handoff for the next chapter.

    This deliberately contains only committed facts and explicit quality risks;
    it is not a second outline and cannot invent story content.
    """
    story = arbiter.get("story_confirmed", {})
    world = arbiter.get("world_rulings", {})
    character = observer.get("character_diff", {})
    fact_sheet = {
        "chapter": chapter,
        "landed": story.get("landed", []) if isinstance(story, dict) else [],
        "deviated": story.get("deviated", []) if isinstance(story, dict) else [],
        "world_committed": [
            item for item in (world.get("entries", []) if isinstance(world, dict) else [])
            if isinstance(item, dict) and item.get("verdict") == "adopt"
        ],
        "character_changes": character,
        "asset_changes": arbiter.get("asset_reconciliation", {}),
        "new_hooks": arbiter.get("new_hooks", []),
        "new_debts": arbiter.get("new_debts", []),
        "evidence_rule": "仅将正文有证据且裁决为已提交的内容视为事实",
    }
    quality_flags = observer.get("quality_flags", [])
    blocked = arbiter.get("blocked", [])
    constraints = {
        "chapter": chapter,
        "must_preserve": [
            "不得覆盖本章已提交的世界、角色、资产和伏笔事实",
            "不得把 pending 或 conflict 当作已确认设定",
        ],
        "quality_flags": quality_flags if isinstance(quality_flags, list) else [],
        "retry": arbiter.get("retry", []),
        "blocked": blocked if isinstance(blocked, list) else [],
        "beat_coverage": observer.get("beat_coverage", []),
        "reader_payoff": observer.get("reader_payoff", {}),
        "ending_pressure": observer.get("ending_pressure", {}),
        "next_step": "先处理 blocking 项；无 blocking 项时由章纲导演决定如何吸收 warning",
    }
    fact_path = f"story/{chapter}/chapter_fact_sheet.json"
    constraint_path = f"story/{chapter}/next_chapter_constraints.json"
    _write_json(fact_path, fact_sheet)
    _write_json(constraint_path, constraints)
    _write_text(f"story/{chapter}/chapter_fact_sheet.md", _render_document(fact_path, fact_sheet))
    _write_text(f"story/{chapter}/next_chapter_constraints.md", _render_document(constraint_path, constraints))
    return _json_sha256(fact_path), _json_sha256(constraint_path)


def _post_hoc(args: argparse.Namespace) -> None:
    chapter = _normalize_chapter(args.chapter)
    arbiter = _read_json("cache/arbiter/arb_output.json")
    observer = _read_json("cache/observer/obs_output.json")
    if not isinstance(arbiter, dict) or not isinstance(observer, dict):
        raise ValueError("后验输出必须是 JSON 对象")

    _write_json(
        f"story/{chapter}/diff_world_resolved.json",
        arbiter.get("world_rulings", {"entries": []}),
    )
    _write_json(
        f"story/{chapter}/diff_story_confirmed.json",
        arbiter.get(
            "story_confirmed",
            {"landed": [], "missed": [], "deviated": [], "unplanned": []},
        ),
    )
    _write_json(
        f"story/{chapter}/diff_character.json",
        observer.get("character_diff", {}),
    )
    _write_json(
        f"story/{chapter}/asset_candidates.json",
        observer.get("asset_candidates", observer.get("asset_diff", [])),
    )
    reconciliation = arbiter.get("asset_reconciliation", {})
    if not isinstance(reconciliation, dict):
        reconciliation = {}
    _write_json(f"story/{chapter}/asset_reconciliation.json", reconciliation)

    world_state_sha, world_events_sha = _merge_world_post_hoc(chapter, arbiter)
    character_state_sha, character_minor_sha = _merge_character_post_hoc(chapter, observer)

    _ensure_indexes()
    _write_json("archive/post_hoc_hooks.json", arbiter.get("new_hooks", []))
    _write_json("archive/post_hoc_debts.json", arbiter.get("new_debts", []))
    _merge_index("hooks", "archive/post_hoc_hooks.json")
    _merge_index("debts", "archive/post_hoc_debts.json")
    changes = reconciliation.get("changes", []) or reconciliation.get("events", []) or arbiter.get("asset_changes", []) or []
    new_assets = reconciliation.get("new_assets", []) or arbiter.get("new_assets", []) or []
    if not isinstance(changes, list) or not isinstance(new_assets, list):
        raise ValueError("后验资产 changes/events 和 new_assets 必须是数组")
    asset_events_applied = _apply_asset_changes([*new_assets, *changes], chapter, "cache/arbiter/arb_output.json")
    _render_indexes()
    _render_asset_snapshots(chapter)
    _persist_role_aliases(chapter)
    fact_sheet_sha, next_constraints_sha = _write_chapter_context(chapter, observer, arbiter)
    receipt = {
        "chapter": chapter,
        "body_sha256": _body_sha256(chapter),
        "observer_sha256": hashlib.sha256(json.dumps(observer, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest(),
        "arbiter_sha256": hashlib.sha256(json.dumps(arbiter, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest(),
        "world_state_sha256": world_state_sha,
        "world_events_sha256": world_events_sha,
        "character_state_sha256": character_state_sha,
        "character_minor_sha256": character_minor_sha,
        "asset_snapshot_sha256": _json_sha256(f"story/{chapter}/asset_snapshot.json"),
        "chapter_fact_sheet_sha256": fact_sheet_sha,
        "next_chapter_constraints_sha256": next_constraints_sha,
        "asset_events_applied": asset_events_applied,
        "state_commit": arbiter.get("state_commit", {"world": [], "character": [], "story": [], "asset": []}),
        "quality_flags": observer.get("quality_flags", []),
        "beat_coverage": observer.get("beat_coverage", []),
        "reader_payoff": observer.get("reader_payoff", {}),
        "ending_pressure": observer.get("ending_pressure", {}),
        "retry": arbiter.get("retry", []),
        "blocked": arbiter.get("blocked", []),
        "commit_status": "blocked" if arbiter.get("blocked") else ("retry" if arbiter.get("retry") else "committed"),
        "updated_by": "post-hoc",
    }
    _write_json(f"story/{chapter}/post_hoc_receipt.json", receipt)


def _render(args: argparse.Namespace) -> None:
    _render_files(args.inputs, args.outputs)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="ZLaoliu Novel 纯本地存档工具")
    commands = parser.add_subparsers(dest="command", required=True)

    prepare = commands.add_parser("prepare", help="检查并准备本地工作区")
    prepare.add_argument("--require", default="", help="必须存在的相对文件，逗号分隔")
    prepare.add_argument("--require-roles", default="", help="必须存在的逻辑文件角色，逗号分隔")
    prepare.add_argument("--context", action="store_true", help="构建章节生产上下文")
    prepare.add_argument("--chapter", default="", help="当前章节号，用于渲染资产上下文")
    prepare.add_argument("--previous-chapter", default="", help="续章时必须已完成后验的上一章")
    prepare.set_defaults(handler=_prepare)

    checkpoint = commands.add_parser("checkpoint", help="校验并索引阶段产物")
    checkpoint.add_argument(
        "--files",
        default="",
        help="必须存在的相对文件，逗号分隔",
    )
    checkpoint.add_argument("--merge-hooks", default="", help="要合并的伏笔 JSON")
    checkpoint.add_argument("--merge-debts", default="", help="要合并的债务 JSON")
    checkpoint.add_argument("--merge-assets", default="", help="要合并的叙事资产计划 JSON")
    checkpoint.add_argument("--chapter", default="", help="资产计划所属章节号")
    checkpoint.set_defaults(handler=_checkpoint)

    render = commands.add_parser("render", help="将本地 JSON 渲染为 Markdown")
    render.add_argument("--inputs", required=True, help="输入 JSON，逗号分隔")
    render.add_argument("--outputs", required=True, help="输出 Markdown，逗号分隔")
    render.set_defaults(handler=_render)

    post_hoc = commands.add_parser("post-hoc", help="归档章节后验结果")
    post_hoc.add_argument("--chapter", required=True, help="章节号")
    post_hoc.set_defaults(handler=_post_hoc)
    return parser


def main() -> None:
    args = _parser().parse_args()
    args.handler(args)


if __name__ == "__main__":
    main()
