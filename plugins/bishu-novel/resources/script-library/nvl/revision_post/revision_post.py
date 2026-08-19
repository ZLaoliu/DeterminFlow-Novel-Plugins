#!/usr/bin/env python3
"""Prepare and apply validated, workspace-local narrative revisions."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


MANIFEST_PATH = "cache/revision/context_manifest.json"
CONTEXT_PATH = "cache/revision/context.md"
PLAN_PATH = "cache/revision/revision_plan.json"
RESULT_PATH = "cache/revision/revision_result.json"
REQUEST_PATH = "cache/revision/revision_request.json"
EVENTS_PATH = "archive/revision_events.json"
ASSETS_PATH = "archive/assets.json"
ASSET_EVENTS_PATH = "archive/asset_events.json"
FILE_ROLES_PATH = "meta/file_roles.json"
ALLOWED_OPERATIONS = {
    "replace_json_pointer",
    "replace_markdown_section",
    "replace_text",
    "append_markdown_item",
}
STAGE_ROOTS = {
    "worldview": ("world", "meta", "archive"),
    "characters": ("cache/character", "meta", "world", "archive"),
    "story_rules": ("cache/story_plan", "meta", "world", "cache/character", "archive"),
    "volume_outline": ("outline", "cache/volume_outline", "cache/master_outline", "meta", "world", "archive"),
    "near_outline": ("outline", "cache/near_outline", "cache/volume_outline", "cache/master_outline", "meta", "archive"),
    "chapters": ("story", "outline", "meta", "archive", "cache/sync"),
}
TEXT_SUFFIXES = {".md", ".json", ".txt"}
MAX_FILE_CHARS = 120_000
MAX_CONTEXT_CHARS = 650_000


def _workspace() -> Path:
    return Path.cwd().resolve()


def _path(raw: str, *, must_exist: bool = False) -> Path:
    candidate = Path(str(raw or ""))
    if not str(raw).strip() or candidate.is_absolute() or ".." in candidate.parts:
        raise ValueError(f"只允许工作区内相对路径: {raw}")
    resolved = (_workspace() / candidate).resolve()
    if not resolved.is_relative_to(_workspace()):
        raise ValueError(f"路径不能离开工作区: {raw}")
    if must_exist and not resolved.is_file():
        raise FileNotFoundError(f"修改目标不存在: {raw}")
    return resolved


def _relative(path: Path) -> str:
    return path.resolve().relative_to(_workspace()).as_posix()


def _hash_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json_atomic(path: Path, value: Any) -> None:
    text = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    _write_text_atomic(path, text)


def _write_text_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
        Path(temporary).replace(path)
    except Exception:
        Path(temporary).unlink(missing_ok=True)
        raise


def _write_bytes_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        Path(temporary).replace(path)
    except Exception:
        Path(temporary).unlink(missing_ok=True)
        raise


def _logical_role(relative: str) -> str:
    normal = relative.lower()
    exact = {
        "world/world_bible.json": "world_bible",
        "meta/world_foundation.md": "worldview_rendered",
        "meta/character_profiles.md": "character_profiles_rendered",
        "meta/story_plan.md": "story_rules_rendered",
        "cache/story_plan/story_plan.json": "story_rules_source",
        "outline/master_outline.md": "master_outline",
        "outline/volume_outline_v2.md": "volume_outline_rendered",
        "outline/near_term_outline_v2.md": "near_outline_rendered",
        "archive/assets.json": "narrative_assets",
        "archive/asset_events.json": "narrative_asset_events",
        "archive/hooks.json": "narrative_hooks_source",
        "meta/hooks.md": "narrative_hooks_rendered",
        "archive/debts.json": "narrative_debts_source",
        "meta/debts.md": "narrative_debts_rendered",
    }
    if normal in exact:
        return exact[normal]
    if normal.startswith("world/modules/"):
        return "world_module"
    if normal.startswith("cache/character/deep/"):
        return "character_deep_source"
    if normal.startswith("cache/character/"):
        return "character_source"
    if normal.startswith("cache/volume_outline/"):
        return "volume_outline_source"
    if normal.startswith("cache/near_outline/"):
        return "near_outline_source"
    if normal.startswith("cache/master_outline/"):
        return "master_outline_source"
    if re.fullmatch(r"story/[^/]+/chapter_outline\.json", normal):
        return "chapter_outline_source"
    if re.fullmatch(r"story/[^/]+/chapter_outline\.md", normal):
        return "chapter_outline_rendered"
    if normal.startswith("story/"):
        return "chapter_material"
    return "related_material"


def _role_overrides() -> dict[str, str]:
    """允许书籍用自定义文件名声明同一逻辑文件角色。"""
    path = _workspace() / "meta" / "file_roles.json"
    if not path.is_file():
        return {}
    try:
        data = _read_json(path)
    except (OSError, json.JSONDecodeError):
        return {}
    mapping = data.get("files", data) if isinstance(data, dict) else {}
    if not isinstance(mapping, dict):
        return {}
    return {
        str(key).replace("\\", "/").lstrip("/"): str(value)
        for key, value in mapping.items()
        if str(key).strip() and str(value).strip()
    }


def _target_chapter_number(target: Any) -> int | None:
    """从书籍管理卡片目标中提取章节号，用于正文抽卡的最小上下文。"""
    if not isinstance(target, dict):
        return None
    candidates: list[str] = []
    source_id = target.get("source_id")
    if source_id:
        candidates.append(str(source_id))
    section_path = target.get("section_path")
    if isinstance(section_path, list):
        candidates.extend(str(item) for item in section_path[:2])
    for value in candidates:
        match = re.search(r"(?<!\d)(\d{1,8})(?!\d)", value)
        if match:
            try:
                return int(match.group(1))
            except ValueError:
                continue
    return None


def _collect_files(stage: str, target: Any = None) -> list[Path]:
    roots = STAGE_ROOTS.get(stage)
    if roots is None:
        raise ValueError(f"不支持的修改阶段: {stage}")
    found: dict[str, Path] = {}
    chapter_number = _target_chapter_number(target)
    target_role = str(target.get("logical_role") or "") if isinstance(target, dict) else ""
    for raw_root in roots:
        root = _workspace() / raw_root
        if root.is_file() and root.suffix.lower() in TEXT_SUFFIXES:
            found[_relative(root)] = root
        elif root.is_dir():
            for path in root.rglob("*"):
                if not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES:
                    continue
                relative = _relative(path)
                if relative.startswith("cache/revision/") or relative == EVENTS_PATH:
                    continue
                # 正文可能达到数百万字；默认不加载正文。单卡正文抽卡时只加载目标章节。
                chapter_match = re.fullmatch(r"story/([^/]+)/chapter\.md", relative)
                if chapter_match:
                    if stage != "chapters" or target_role != "chapter_body":
                        continue
                    directory_number = re.search(r"\d+", chapter_match.group(1))
                    if chapter_number is None or directory_number is None or int(directory_number.group(0)) != chapter_number:
                        continue
                found[relative] = path
    return [found[key] for key in sorted(found)]


def prepare(stage: str) -> None:
    request = _read_json(_path(REQUEST_PATH, must_exist=True))
    if not isinstance(request, dict) or request.get("stage") != stage:
        raise ValueError("修改请求与目标阶段不一致")
    role_overrides = _role_overrides()
    entries: list[dict[str, Any]] = []
    blocks = ["# 可修改文件上下文", "", f"目标阶段：{stage}", ""]
    used = sum(len(item) for item in blocks)
    target = request.get("target") if isinstance(request.get("target"), dict) else None
    for path in _collect_files(stage, target):
        raw = path.read_bytes()
        relative = _relative(path)
        entry = {
            "path": relative,
            "logical_role": role_overrides.get(relative, _logical_role(relative)),
            "sha256": _hash_bytes(raw),
            "size": len(raw),
            "included": False,
        }
        text = raw.decode("utf-8", errors="replace")
        excerpt = text[:MAX_FILE_CHARS]
        block = f"## {relative}\n\n逻辑角色：{entry['logical_role']}\nSHA256：{entry['sha256']}\n\n```text\n{excerpt}\n```\n\n"
        if used + len(block) <= MAX_CONTEXT_CHARS:
            blocks.append(block)
            used += len(block)
            entry["included"] = True
            entry["truncated"] = len(excerpt) < len(text)
        entries.append(entry)
    if not entries:
        raise FileNotFoundError(f"工作区中没有找到 {stage} 可修改资料")
    manifest = {
        "schema_version": 1,
        "stage": stage,
        "mode": str(request.get("mode") or ""),
        "request_id": str(request.get("request_id") or ""),
        "target_fingerprint": str(request.get("target_fingerprint") or ""),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "files": entries,
    }
    _write_json_atomic(_path(MANIFEST_PATH), manifest)
    _write_text_atomic(_path(CONTEXT_PATH), "".join(blocks))


def _normalise_plan(path: Path) -> dict[str, Any]:
    data = _read_json(path)
    plan = data.get("revision_plan") if isinstance(data, dict) else None
    if not isinstance(plan, dict):
        raise ValueError("顶层必须包含 revision_plan 对象")
    return plan


def _manifest_files() -> dict[str, dict[str, Any]]:
    manifest = _read_json(_path(MANIFEST_PATH, must_exist=True))
    files = manifest.get("files") if isinstance(manifest, dict) else None
    if not isinstance(files, list):
        raise ValueError("修改上下文清单无效")
    return {str(item.get("path")): item for item in files if isinstance(item, dict)}


def _request() -> dict[str, Any]:
    data = _read_json(_path(REQUEST_PATH, must_exist=True))
    if not isinstance(data, dict):
        raise ValueError("修改请求无效")
    return data


def _assert_alignment(plan: dict[str, Any], manifest: dict[str, dict[str, Any]]) -> None:
    touched = {str(item.get("path") or "") for item in plan.get("patches", [])}
    roles = {str(manifest[path].get("logical_role") or "") for path in touched if path in manifest}
    pairs = (
        {"world_bible", "worldview_rendered"},
        {"character_source", "character_profiles_rendered"},
        {"character_deep_source", "character_profiles_rendered"},
        {"story_rules_source", "story_rules_rendered"},
        {"master_outline_source", "master_outline"},
        {"volume_outline_source", "volume_outline_rendered"},
        {"near_outline_source", "near_outline_rendered"},
        {"narrative_hooks_source", "narrative_hooks_rendered"},
        {"narrative_debts_source", "narrative_debts_rendered"},
    )
    for pair in pairs:
        present = roles & pair
        if present and len(present) != len(pair):
            raise ValueError(f"修改必须同时对齐关联文件: {'、'.join(sorted(pair))}")
    chapter_outline_dirs = {
        str(Path(path).parent).replace("\\", "/")
        for path in touched
        if re.fullmatch(r"story/[^/]+/chapter_outline\.(json|md)", path)
    }
    for directory in chapter_outline_dirs:
        pair = {f"{directory}/chapter_outline.json", f"{directory}/chapter_outline.md"}
        available = pair & set(manifest)
        if available and touched & pair != available:
            raise ValueError(f"修改章纲必须同时对齐源文件与展示文件: {directory}")


def _assert_target_scope(plan: dict[str, Any], request: dict[str, Any]) -> None:
    """card 模式下禁止把一个章节卡片的修改扩散到其他章节。"""
    if str(request.get("mode") or "") != "card":
        return
    target = request.get("target")
    if not isinstance(target, dict):
        return
    role = str(target.get("logical_role") or "")
    if not role.startswith("chapter_"):
        return
    chapter_number = _target_chapter_number(target)
    if chapter_number is None:
        raise ValueError("章节卡片缺少可校验的章节号")
    for index, patch in enumerate(plan.get("patches", []), 1):
        relative = str(patch.get("path") or "")
        match = re.match(r"story/([^/]+)/", relative)
        if not match:
            continue
        directory_number = re.search(r"\d+", match.group(1))
        if directory_number is None or int(directory_number.group(0)) != chapter_number:
            raise ValueError(f"章节卡片修改越界：补丁 {index} 不属于第 {chapter_number} 章")


def validate(plan_path: str = PLAN_PATH) -> dict[str, Any]:
    plan = _normalise_plan(_path(plan_path, must_exist=True))
    manifest = _manifest_files()
    request = _request()
    if str(plan.get("request_id") or "") != str(request.get("request_id") or ""):
        raise ValueError("修改计划不是当前请求生成的结果")
    mode = str(plan.get("mode") or "")
    if mode not in {"card", "batch"} or mode != str(request.get("mode") or ""):
        raise ValueError("revision_plan.mode 必须与修改请求一致")
    if str(plan.get("stage") or "") != str(request.get("stage") or ""):
        raise ValueError("revision_plan.stage 必须与修改请求一致")
    if str(plan.get("target_fingerprint") or "") != str(request.get("target_fingerprint") or ""):
        raise ValueError("revision_plan.target_fingerprint 必须与目标卡片一致")
    patches = plan.get("patches")
    if not isinstance(patches, list) or not patches:
        raise ValueError("revision_plan.patches 必须是非空数组")
    seen: set[tuple[str, str, str]] = set()
    for index, patch in enumerate(patches, 1):
        if not isinstance(patch, dict):
            raise ValueError(f"补丁 {index} 必须是对象")
        relative = str(patch.get("path") or "")
        operation = str(patch.get("operation") or "")
        if relative not in manifest:
            raise ValueError(f"补丁 {index} 引用了清单外文件: {relative}")
        if relative in {ASSETS_PATH, ASSET_EVENTS_PATH}:
            raise ValueError(f"补丁 {index} 不能直接修改叙事资产账本，请使用 asset_updates")
        if relative == FILE_ROLES_PATH:
            raise ValueError(f"补丁 {index} 不能修改文件角色映射")
        if operation not in ALLOWED_OPERATIONS:
            raise ValueError(f"补丁 {index} 操作不受支持: {operation}")
        expected = str(patch.get("expected_sha256") or "")
        if expected != manifest[relative].get("sha256"):
            raise ValueError(f"补丁 {index} 的 expected_sha256 与上下文清单不一致")
        selector = json.dumps(patch.get("selector") or {}, ensure_ascii=False, sort_keys=True)
        key = (relative, operation, selector)
        if key in seen:
            raise ValueError(f"补丁 {index} 重复修改同一目标")
        seen.add(key)
        if operation == "replace_json_pointer" and not str((patch.get("selector") or {}).get("json_pointer") or "").startswith("/"):
            raise ValueError(f"补丁 {index} 缺少合法 json_pointer")
        if operation == "replace_markdown_section":
            headings = (patch.get("selector") or {}).get("heading_path")
            if not isinstance(headings, list) or not headings:
                raise ValueError(f"补丁 {index} 缺少 heading_path")
        if operation == "replace_text" and not str((patch.get("selector") or {}).get("old") or ""):
            raise ValueError(f"补丁 {index} 缺少待替换原文")
    report = plan.get("alignment_report")
    if not isinstance(report, dict) or not isinstance(report.get("checked_files"), list):
        raise ValueError("必须提供 alignment_report.checked_files")
    asset_updates = plan.get("asset_updates", [])
    if not isinstance(asset_updates, list):
        raise ValueError("asset_updates 必须是数组")
    for index, update in enumerate(asset_updates, 1):
        if not isinstance(update, dict) or not str(update.get("asset_id") or ""):
            raise ValueError(f"资产更新 {index} 缺少 asset_id")
        if not isinstance(update.get("changes"), dict) or not update["changes"]:
            raise ValueError(f"资产更新 {index} 缺少 changes")
        if not str(update.get("reason") or "").strip():
            raise ValueError(f"资产更新 {index} 缺少 reason")
    if asset_updates:
        for relative in (ASSETS_PATH, ASSET_EVENTS_PATH):
            if relative not in manifest:
                raise ValueError(f"资产更新缺少账本版本清单: {relative}")
        if str(plan.get("assets_sha256") or "") != str(manifest[ASSETS_PATH].get("sha256") or ""):
            raise ValueError("资产账本在上下文建立后已变化")
        if str(plan.get("asset_events_sha256") or "") != str(manifest[ASSET_EVENTS_PATH].get("sha256") or ""):
            raise ValueError("资产事件日志在上下文建立后已变化")
    _assert_alignment(plan, manifest)
    _assert_target_scope(plan, request)
    return plan


def _decode_pointer_token(token: str) -> str:
    return token.replace("~1", "/").replace("~0", "~")


def _replace_json_pointer(text: str, pointer: str, value: Any) -> str:
    data = json.loads(text)
    tokens = [_decode_pointer_token(item) for item in pointer.split("/")[1:]]
    if not tokens:
        raise ValueError("不允许替换 JSON 根对象")
    current = data
    for token in tokens[:-1]:
        current = current[int(token)] if isinstance(current, list) else current[token]
    last = tokens[-1]
    if isinstance(current, list):
        current[int(last)] = value
    else:
        if last not in current:
            raise KeyError(f"JSON 指针目标不存在: {pointer}")
        current[last] = value
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def _heading_title(raw: str) -> str:
    return re.sub(r"[*_`]", "", raw).strip()


def _replace_markdown_section(text: str, headings: list[str], content: str) -> str:
    lines = text.splitlines()
    stack: list[str] = []
    start = end = level = None
    for index, line in enumerate(lines):
        match = re.match(r"^(#{1,6})\s+(.+?)\s*$", line)
        if not match:
            continue
        current_level = len(match.group(1))
        stack = stack[:current_level - 1]
        stack.append(_heading_title(match.group(2)))
        if stack == [_heading_title(item) for item in headings]:
            start, level = index + 1, current_level
            continue
        if start is not None and current_level <= int(level):
            end = index
            break
    if start is None:
        raise KeyError(f"Markdown 标题路径不存在: {' > '.join(headings)}")
    if end is None:
        end = len(lines)
    replacement = content.strip().splitlines()
    while start < end and not lines[start].strip():
        start += 1
    while end > start and not lines[end - 1].strip():
        end -= 1
    lines[start:end] = replacement
    return "\n".join(lines).rstrip() + "\n"


def _apply_patch(text: str, patch: dict[str, Any]) -> str:
    operation = patch["operation"]
    selector = patch.get("selector") or {}
    if operation == "replace_json_pointer":
        return _replace_json_pointer(text, selector["json_pointer"], patch.get("value"))
    if operation == "replace_markdown_section":
        return _replace_markdown_section(text, selector["heading_path"], str(patch.get("content") or ""))
    if operation == "replace_text":
        old = str(selector["old"])
        count = text.count(old)
        if count != 1:
            raise ValueError(f"replace_text 原文必须恰好出现一次，实际 {count} 次")
        return text.replace(old, str(patch.get("content") or ""), 1)
    if operation == "append_markdown_item":
        addition = str(patch.get("content") or "").strip()
        return text.rstrip() + "\n\n" + addition + "\n"
    raise ValueError(f"未知补丁操作: {operation}")


def _preserve_newline_style(original: str, revised: str) -> str:
    """避免未实际修改的卡片仅因 Windows 换行符被判定为变化。"""
    if "\r\n" in original and "\r\n" not in revised:
        return revised.replace("\n", "\r\n")
    return revised


def _apply_asset_updates(plan: dict[str, Any], pending: dict[Path, str]) -> list[dict[str, Any]]:
    updates = plan.get("asset_updates") or []
    if not updates:
        return []
    assets_path = _path(ASSETS_PATH, must_exist=True)
    events_path = _path(ASSET_EVENTS_PATH)
    if _hash_bytes(assets_path.read_bytes()) != str(plan.get("assets_sha256") or ""):
        raise RuntimeError("资产账本已在抽卡期间变化，请刷新后重试")
    if not events_path.is_file() or _hash_bytes(events_path.read_bytes()) != str(plan.get("asset_events_sha256") or ""):
        raise RuntimeError("资产事件日志已在抽卡期间变化，请刷新后重试")
    assets = _read_json(assets_path)
    events = _read_json(events_path) if events_path.is_file() else []
    if not isinstance(assets, list) or not isinstance(events, list):
        raise ValueError("叙事资产索引或事件日志不是数组")
    by_id = {str(item.get("id")): item for item in assets if isinstance(item, dict)}
    emitted = []
    for update in updates:
        asset_id = str(update["asset_id"])
        asset = by_id.get(asset_id)
        if asset is None:
            raise KeyError(f"叙事资产不存在: {asset_id}")
        before_version = int(asset.get("version") or 1)
        for key, value in update["changes"].items():
            if key in {"id", "version", "uses_remaining", "uses_total"}:
                raise ValueError(f"抽卡修改不能直接改叙事资产受保护字段: {key}")
            asset[key] = value
        asset["version"] = before_version + 1
        event = {
            "event_id": f"revision:{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')}:{asset_id}",
            "asset_id": asset_id,
            "action": "revision_update",
            "reason": update["reason"],
            "changes": update["changes"],
            "before_version": before_version,
            "after_version": asset["version"],
        }
        events.append(event)
        emitted.append(event)
    pending[assets_path] = json.dumps(assets, ensure_ascii=False, indent=2) + "\n"
    pending[events_path] = json.dumps(events, ensure_ascii=False, indent=2) + "\n"
    return emitted


def apply(plan_path: str = PLAN_PATH) -> None:
    plan = validate(plan_path)
    pending: dict[Path, str] = {}
    changes: list[dict[str, Any]] = []
    for patch in plan["patches"]:
        path = _path(patch["path"], must_exist=True)
        original = pending.get(path, path.read_text(encoding="utf-8"))
        actual_hash = _hash_bytes(path.read_bytes())
        if actual_hash != patch["expected_sha256"]:
            raise RuntimeError(f"文件已在抽卡期间变化，请刷新后重试: {patch['path']}")
        revised = _apply_patch(original, patch)
        # Path.read_text() normalizes CRLF on Windows, so inspect bytes too.
        if b"\r\n" in path.read_bytes() and "\r\n" not in revised:
            revised = revised.replace("\n", "\r\n")
        else:
            revised = _preserve_newline_style(original, revised)
        pending[path] = revised
    asset_events = _apply_asset_updates(plan, pending)
    for path, revised in pending.items():
        before = path.read_bytes() if path.exists() else b""
        after = revised.encode("utf-8")
        if before == after:
            continue
        changes.append({
            "path": _relative(path),
            "before_sha256": _hash_bytes(before),
            "after_sha256": _hash_bytes(after),
        })
    if not changes:
        raise ValueError("修改计划没有产生任何实际变化")
    events_path = _path(EVENTS_PATH)
    history = _read_json(events_path) if events_path.is_file() else []
    if not isinstance(history, list):
        raise ValueError("修订历史必须是数组")
    event = {
        "revision_id": f"rev_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')}",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "request_id": plan.get("request_id", ""),
        "target_fingerprint": plan.get("target_fingerprint", ""),
        "mode": plan["mode"],
        "stage": plan.get("stage"),
        "summary": plan.get("summary", ""),
        "changes": changes,
        "asset_events": [item["event_id"] for item in asset_events],
        "alignment_report": plan.get("alignment_report", {}),
    }
    history.append(event)
    result_path = _path(RESULT_PATH)
    to_write: dict[Path, bytes] = {
        path: revised.encode("utf-8") for path, revised in pending.items()
    }
    to_write[events_path] = (json.dumps(history, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    to_write[result_path] = (json.dumps({"success": True, **event}, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    originals = {path: path.read_bytes() if path.is_file() else None for path in to_write}
    try:
        for path, data in to_write.items():
            _write_bytes_atomic(path, data)
    except Exception:
        # 尽力恢复本次提交涉及的所有文件，避免源文件和索引只更新一半。
        for path, original in originals.items():
            try:
                if original is None:
                    path.unlink(missing_ok=True)
                else:
                    _write_bytes_atomic(path, original)
            except OSError:
                pass
        raise


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    prepare_parser = sub.add_parser("prepare")
    prepare_parser.add_argument("--stage", required=True)
    validate_parser = sub.add_parser("validate")
    validate_parser.add_argument("--input", default=PLAN_PATH)
    apply_parser = sub.add_parser("apply")
    apply_parser.add_argument("--input", default=PLAN_PATH)
    args = parser.parse_args()
    if args.command == "prepare":
        prepare(args.stage)
    elif args.command == "validate":
        validate(args.input)
    else:
        apply(args.input)


if __name__ == "__main__":
    main()
