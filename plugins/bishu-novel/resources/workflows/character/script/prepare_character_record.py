"""Expose the loop's current character record through a stable file path."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,79}$")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--character-id", required=True)
    parser.add_argument("--deep-dir", default="cache/character/deep")
    parser.add_argument("--output", default="cache/character/current_record.json")
    args = parser.parse_args()

    character_id = str(args.character_id).strip()
    if not SAFE_ID.fullmatch(character_id):
        raise SystemExit("非法 character_id")
    source = Path(args.deep_dir) / f"{character_id}.json"
    target = Path(args.output)
    target.parent.mkdir(parents=True, exist_ok=True)
    if source.is_file():
        try:
            payload = json.loads(source.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise SystemExit(f"当前角色档案无法读取: {exc}") from exc
    else:
        payload = {}
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"<script_out>已准备角色 {character_id} 的现有档案</script_out>")


if __name__ == "__main__":
    main()
