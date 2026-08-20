"""Validate the story-level constraint contract before it is archived."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


BRIEF_FIELDS = (
    "core_selling_point", "reader_promise", "protagonist_start", "core_desire",
    "initial_predicament", "golden_finger_cycle", "growth_route", "power_ceiling",
    "target_length", "platform_tendency", "pace_density", "story_drive",
)
SUPPORTED_DRIVERS = {
    "升级", "经营", "悬疑", "关系", "日常", "生存", "冒险", "复仇",
    "progression", "management", "mystery", "relationship", "slice_of_life", "survival",
}
DRIVER_ALIASES = {
    "upgrade": "progression",
    "growth": "progression",
    "成长": "progression",
    "management_sim": "management",
    "悬疑推理": "mystery",
    "感情": "relationship",
    "日常生活": "slice_of_life",
}
PLACEHOLDERS = {"", "待定", "未知", "未填写", "暂无", "todo", "tbd", "unknown", "none", "null", "string"}


def empty(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip().lower() in PLACEHOLDERS
    if isinstance(value, (list, dict)):
        return not value
    return False


def normalise(path: Path) -> Any:
    """Repair enum spelling aliases while preserving unresolved story decisions."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict) or not isinstance(data.get("story_plan"), dict):
        return data
    driver = data["story_plan"].get("driver_profile")
    if isinstance(driver, dict):
        raw = str(driver.get("primary") or "").strip()
        mapped = DRIVER_ALIASES.get(raw.lower(), DRIVER_ALIASES.get(raw, raw))
        if mapped != raw:
            driver["primary"] = mapped
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return data


def validate(path: Path) -> list[str]:
    if not path.is_file():
        return [f"缺少文件 {path.as_posix()}"]
    try:
        data = normalise(path)
    except (OSError, json.JSONDecodeError) as exc:
        return [f"JSON 无法读取: {exc}"]
    if not isinstance(data, dict) or set(data) != {"story_plan"}:
        return ["顶层必须且只能包含 story_plan"]
    plan = data["story_plan"]
    if not isinstance(plan, dict):
        return ["story_plan 必须是对象"]
    errors: list[str] = []

    contract = plan.get("creative_contract")
    if not isinstance(contract, dict):
        errors.append("creative_contract 必须是对象")
    else:
        for key in BRIEF_FIELDS:
            if key not in contract or empty(contract[key]):
                errors.append(f"创作简报缺少非空字段 {key}")

    driver = plan.get("driver_profile")
    if not isinstance(driver, dict) or empty(driver.get("primary")):
        errors.append("driver_profile.primary 缺失")
    elif str(driver["primary"]).strip() not in SUPPORTED_DRIVERS:
        errors.append(f"不支持的主驱动类型: {driver['primary']}")

    ladder = plan.get("goal_ladder")
    if isinstance(ladder, dict):
        items = [(level, ladder.get(level)) for level in ("opening", "stage", "volume", "long_term")]
    elif isinstance(ladder, list):
        items = [(str(item.get("level", index)), item) for index, item in enumerate(ladder, start=1) if isinstance(item, dict)]
        levels = {level for level, _ in items}
        for required_level in ("opening", "stage", "volume", "long_term"):
            if required_level not in levels:
                errors.append(f"goal_ladder 缺少层级 {required_level}")
    else:
        errors.append("goal_ladder 必须是对象或数组")
        items = []
    for level, item in items:
        if not isinstance(item, dict):
            errors.append(f"goal_ladder.{level} 必须是对象")
            continue
        for field in ("goal", "obstacle", "failure_cost", "reward", "next_pressure"):
            if field not in item or empty(item[field]):
                errors.append(f"goal_ladder.{level}.{field} 缺失")

    for key in ("protagonist_loop", "opposition_ladder", "payoff_contract", "serialization_limits", "anti_repetition_rules"):
        value = plan.get(key)
        if empty(value):
            errors.append(f"{key} 为空")

    issues = plan.get("open_issues", [])
    if not isinstance(issues, list):
        errors.append("open_issues 必须是数组")
    else:
        for index, issue in enumerate(issues, start=1):
            if not isinstance(issue, dict):
                errors.append(f"open_issues[{index}] 必须是对象")
                continue
            severity = str(issue.get("severity", issue.get("level", ""))).lower()
            if severity in {"blocking", "阻塞", "critical", "高"}:
                errors.append(f"存在阻塞性 open_issue[{index}]")

    serialized = json.dumps(plan, ensure_ascii=False).lower()
    for marker in PLACEHOLDERS - {""}:
        if f'"{marker}"' in serialized:
            errors.append(f"仍包含占位词 {marker}")
            break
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
    print(f"validated {args.file} as story_plan")


if __name__ == "__main__":
    main()
