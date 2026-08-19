"""Validate the independent, strategy-level writing style profile."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


PLACEHOLDERS = {"", "待定", "未知", "未填写", "暂无", "todo", "tbd", "unknown", "string"}


def empty(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip().lower() in PLACEHOLDERS
    if isinstance(value, (list, dict)):
        return not value
    return False


def validate(path: Path) -> list[str]:
    if not path.is_file():
        return [f"缺少文件 {path.as_posix()}"]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"JSON 无法读取: {exc}"]
    if not isinstance(data, dict):
        return ["风格档案必须是 JSON 对象"]
    errors = []
    for key in ("tone", "narrative_persona", "commandments", "genre_notes"):
        if key not in data or (key != "genre_notes" and empty(data[key])):
            errors.append(f"缺少非空字段 {key}")
    if "commandments" in data and not isinstance(data["commandments"], list):
        errors.append("commandments 必须是数组")
    if "references" in data and not isinstance(data["references"], list):
        errors.append("references 必须是数组")
    serialized = json.dumps(data, ensure_ascii=False).lower()
    if any(f'"{marker}"' in serialized for marker in PLACEHOLDERS - {""}):
        errors.append("风格档案仍包含占位词")
    return errors


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", required=True)
    parser.add_argument("--reject-target", required=True)
    args = parser.parse_args()
    errors = validate(Path(args.file))
    if errors:
        reason = "[schema_invalid] " + "；".join(errors[:12])
        print(f'<WF_REJECT_UPSTREAM target="{args.reject_target}">{reason}</WF_REJECT_UPSTREAM>')
        return
    print(f"validated {args.file} as style_profile")


if __name__ == "__main__":
    main()
