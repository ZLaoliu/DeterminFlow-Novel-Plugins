"""Render the canonical world bible JSON as structured Markdown."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


LABELS = {
    "creative_contract": "创作契约",
    "world_engine": "世界核心引擎",
    "progression_and_golden_finger": "成长体系与金手指",
    "stage_map": "舞台与阶段地图",
    "factions_resources": "势力、资源与晋升",
    "history_culture": "因果历史与活文化",
    "life_costs": "生存代价与风险",
    "information_mysteries": "信息、秘密与揭示",
    "cross_module_rules": "跨模块硬规则",
    "conflict_opportunities": "持续冲突机会",
    "integration_notes": "整合审查记录",
    "essence": "核心定调",
}


def label(key: str) -> str:
    if key in LABELS:
        return LABELS[key]
    return key.replace("_", " ").strip().title()


def scalar(value: object) -> str:
    if isinstance(value, bool):
        return "是" if value else "否"
    return str(value).strip()


def render_value(value: object, level: int) -> list[str]:
    lines: list[str] = []
    if isinstance(value, dict):
        for key, item in value.items():
            lines.append(f"{'#' * min(level, 6)} {label(str(key))}")
            lines.extend(render_value(item, level + 1))
        return lines
    if isinstance(value, list):
        if not value:
            return ["无"]
        for index, item in enumerate(value, start=1):
            if isinstance(item, dict):
                title_key = next((key for key in ("name", "stage", "question", "rule") if key in item), None)
                item_title = item.get(title_key) if title_key else f"条目 {index}"
                lines.append(f"{'#' * min(level, 6)} {scalar(item_title)}")
                remaining = {key: val for key, val in item.items() if key != title_key}
                lines.extend(render_value(remaining, level + 1))
            else:
                lines.append(f"{index}. {scalar(item)}")
        return lines
    return [scalar(value)]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--title", default="世界观基础")
    args = parser.parse_args()

    input_path = Path(args.input)
    data = json.loads(input_path.read_text(encoding="utf-8"))
    bible = data.get("world_bible")
    if not isinstance(bible, dict) or not bible:
        raise ValueError("world_bible.json 缺少非空 world_bible 对象")

    lines = [f"# {args.title}"]
    lines.extend(render_value(bible, 2))
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n\n".join(line for line in lines if line) + "\n", encoding="utf-8")
    print(f"[render_worldview] rendered {input_path} -> {output_path}")


if __name__ == "__main__":
    main()
