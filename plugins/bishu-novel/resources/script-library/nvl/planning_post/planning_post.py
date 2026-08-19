#!/usr/bin/env python3
"""Validate and render the layered novel planning contracts."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


LABELS = {
    "master_outline": "全书总纲",
    "volume_outline": "卷纲",
    "near_outline": "近纲",
    "chapter_outline": "章纲",
    "story_question": "全书核心问题",
    "reader_contract": "读者承诺",
    "route": "全书路线",
    "stages": "卷内阶段",
    "phases": "阶段规划",
    "beats": "章节事件链",
    "volume_number": "卷号",
    "volume_name": "卷名",
    "chapter_range": "章节范围",
    "chapter": "章节号",
    "number": "编号",
    "name": "名称",
    "title": "标题",
    "events": "事件链",
    "key_turns": "关键转折",
    "character_arcs": "角色弧线",
    "target": "阶段目标",
    "state_change": "状态变化",
    "reader_reward": "读者回报",
    "pressure": "后续压力",
    "entry_state": "进入状态",
    "exit_state": "退出状态",
    "purpose": "叙事目的",
    "goal": "目标",
    "obstacle": "阻力",
    "choice": "选择",
    "cost": "代价",
    "result": "结果",
    "next_action": "后续动作",
    "next_pressure": "下一阶段压力",
    "time": "时间",
    "time_advance": "世界时间推进",
    "summary": "情节摘要",
    "protagonist_action": "主角行动",
    "intention": "行动意图",
    "trigger": "触发事件",
    "conflict": "冲突",
    "thought": "主角想法",
    "information_change": "信息变化",
    "character_change": "角色变化",
    "hook": "章末压力",
    "payoff": "回报或兑现",
    "foreshadowing": "伏笔与回收",
    "pacing": "节奏统筹",
    "continuity": "连续性约束",
    "risk": "风险",
    "open_issues": "待处理问题",
    "asset_plan": "叙事资产计划",
    "registrations": "资产注册",
    "actions": "资产动作",
    "asset_id": "资产编号",
    "subtype": "子类型",
    "importance": "重要程度",
    "scope": "作用范围",
    "plant_range": "埋设范围",
    "payoff_range": "回收范围",
    "single_use": "一次性使用",
    "uses_total": "总次数",
    "uses_remaining": "剩余次数",
    "expected_result": "预期结果",
    "unresolved": "未决问题",
    "action": "动作",
    "reason": "原因",
}


def label(key: Any) -> str:
    text = str(key)
    return LABELS.get(text, text.replace("_", " "))


def empty(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip().lower() in {"", "待定", "未知", "未填写", "暂无", "todo", "tbd"}
    return isinstance(value, (list, dict)) and not value


def load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def validate(path: Path, layer: str) -> list[str]:
    if not path.is_file():
        return [f"缺少文件 {path.as_posix()}"]
    try:
        data = load(path)
    except (OSError, json.JSONDecodeError) as exc:
        return [f"JSON 无法读取：{exc}"]
    if not isinstance(data, dict) or layer not in data or not isinstance(data[layer], dict):
        return [f"顶层必须包含对象 {layer}"]

    body = data[layer]
    errors: list[str] = []
    if layer == "asset_plan":
        return validate_asset_plan(body)

    required = {
        "master_outline": ("story_question", "reader_contract", "route", "pacing", "continuity"),
        "volume_outline": ("volume_number", "purpose", "entry_state", "exit_state", "stages", "key_turns"),
        "near_outline": ("volume_number", "phases", "chapter_range"),
        "chapter_outline": ("chapter_number", "purpose", "beats", "ending_pressure"),
    }[layer]
    for key in required:
        if key not in body or empty(body[key]):
            errors.append(f"{layer}.{key} 缺失或为空")

    if layer == "master_outline":
        if not isinstance(body.get("route"), list) or len(body["route"]) < 2:
            errors.append("全书路线至少需要两个阶段")
        route_fields = ("name", "goal", "obstacle", "state_change", "reader_reward", "next_pressure")
        for index, stage in enumerate(body.get("route", []), 1):
            if not isinstance(stage, dict):
                errors.append(f"全书路线阶段 {index} 必须是对象")
                continue
            for field in route_fields:
                if field not in stage or empty(stage[field]):
                    errors.append(f"全书路线阶段 {index} 缺少 {field}")
    elif layer == "volume_outline":
        stages = body.get("stages")
        if not isinstance(stages, list) or len(stages) < 2:
            errors.append("卷内至少需要两个故事阶段")
        stage_fields = ("name", "purpose", "goal", "obstacle", "choice", "cost", "result", "next_pressure")
        for index, stage in enumerate(stages or [], 1):
            if not isinstance(stage, dict):
                errors.append(f"卷内阶段 {index} 必须是对象")
                continue
            for field in stage_fields:
                if field not in stage or empty(stage[field]):
                    errors.append(f"卷内阶段 {index} 缺少 {field}")
        turns = body.get("key_turns")
        if not isinstance(turns, list) or len(turns) < 3:
            errors.append("本卷至少需要三个关键转折")
        elif any(empty(turn) for turn in turns):
            errors.append("关键转折不能包含空条目")
    elif layer == "near_outline":
        phases = body.get("phases")
        if not isinstance(phases, list) or len(phases) < 2:
            errors.append("近纲至少需要两个阶段")
        phase_fields = ("name", "purpose", "entry_state", "goal", "obstacle", "choice", "cost", "result", "next_pressure")
        event_fields = ("chapter", "goal", "conflict", "choice", "cost", "result", "hook", "character_change", "information_change", "foreshadowing", "time_advance")
        for index, phase in enumerate(phases or [], 1):
            if not isinstance(phase, dict) or not isinstance(phase.get("events"), list) or not phase["events"]:
                errors.append(f"近纲阶段 {index} 缺少事件链")
                continue
            for field in phase_fields:
                if field not in phase or empty(phase[field]):
                    errors.append(f"近纲阶段 {index} 缺少 {field}")
            for event_index, event in enumerate(phase["events"], 1):
                if not isinstance(event, dict):
                    errors.append(f"近纲阶段 {index} 事件 {event_index} 必须是对象")
                    continue
                for field in event_fields:
                    if field not in event or empty(event[field]):
                        errors.append(f"近纲阶段 {index} 事件 {event_index} 缺少 {field}")
    else:
        beats = body.get("beats")
        if not isinstance(beats, list) or len(beats) < 2:
            errors.append("章纲至少需要两个事件节点")
        fields = ("time", "protagonist_action", "intention", "trigger", "thought", "choice", "cost", "result", "next_action", "information_change", "character_change", "hook", "foreshadowing")
        for index, beat in enumerate(beats or [], 1):
            if not isinstance(beat, dict):
                errors.append(f"章纲事件 {index} 必须是对象")
                continue
            for field in fields:
                if field not in beat or empty(beat[field]):
                    errors.append(f"章纲事件 {index} 缺少 {field}")
    return errors


ASSET_ACTIONS = {
    "register", "plant", "reveal", "use", "consume", "resolve", "fulfilled",
    "conflict", "update", "upgrade", "transfer", "retire", "archive",
    "invalidate", "lose", "destroy", "expire", "deplete",
}
ASSET_IMPORTANCE = {"core", "major", "supporting", "minor"}


def validate_asset_plan(body: dict[str, Any]) -> list[str]:
    """Validate the machine-facing asset plan without requiring generated IDs."""
    errors: list[str] = []
    if empty(body.get("chapter")):
        errors.append("asset_plan.chapter 缺失或为空")
    for key in ("registrations", "actions", "unresolved"):
        if not isinstance(body.get(key, []), list):
            errors.append(f"asset_plan.{key} 必须是数组")
    registrations = body.get("registrations", [])
    if isinstance(registrations, list):
        for index, item in enumerate(registrations, 1):
            if not isinstance(item, dict):
                errors.append(f"资产注册项 {index} 必须是对象")
                continue
            for field in ("type", "name", "description", "importance"):
                if empty(item.get(field)):
                    errors.append(f"资产注册项 {index} 缺少 {field}")
            if item.get("importance") not in ASSET_IMPORTANCE:
                errors.append(f"资产注册项 {index}.importance 必须是 core/major/supporting/minor")
            single_use = item.get("single_use", False)
            if not isinstance(single_use, bool):
                errors.append(f"资产注册项 {index}.single_use 必须是布尔值")
            uses_total = item.get("uses_total")
            if uses_total is not None and (isinstance(uses_total, bool) or not isinstance(uses_total, int) or uses_total < 0):
                errors.append(f"资产注册项 {index}.uses_total 必须是非负整数")
            uses_remaining = item.get("uses_remaining", uses_total)
            if uses_remaining is not None and (isinstance(uses_remaining, bool) or not isinstance(uses_remaining, int) or uses_remaining < 0):
                errors.append(f"资产注册项 {index}.uses_remaining 必须是非负整数")
            elif uses_total is not None and uses_remaining > uses_total:
                errors.append(f"资产注册项 {index}.uses_remaining 不能大于 uses_total")
            if single_use and uses_total not in (None, 1):
                errors.append(f"资产注册项 {index} 一次性资产的 uses_total 必须为空或 1")
            if single_use and uses_remaining not in (None, 0, 1):
                errors.append(f"资产注册项 {index} 一次性资产的 uses_remaining 必须是 0 或 1")
    actions = body.get("actions", [])
    if isinstance(actions, list):
        planned_consumptions: set[str] = set()
        for index, item in enumerate(actions, 1):
            if not isinstance(item, dict):
                errors.append(f"资产动作 {index} 必须是对象")
                continue
            if empty(item.get("asset_id")) and empty(item.get("id")) and empty(item.get("name")):
                errors.append(f"资产动作 {index} 缺少 asset_id、id 或 name")
            action = str(item.get("action") or "").strip().lower()
            if action not in ASSET_ACTIONS:
                errors.append(f"资产动作 {index}.action 不受支持：{action or '空'}")
            if action in {"use", "consume"} and "count" in item:
                count = item.get("count")
                if isinstance(count, bool) or not isinstance(count, int) or count <= 0:
                    errors.append(f"资产动作 {index}.count 必须是正整数")
            if action in {"use", "consume"}:
                reference = str(item.get("asset_id") or item.get("id") or item.get("name") or "").strip()
                if reference and reference in planned_consumptions:
                    errors.append(f"资产动作 {index} 与本章前面的动作重复消耗同一资产；请合并 count")
                elif reference:
                    planned_consumptions.add(reference)
    unresolved = body.get("unresolved", [])
    if isinstance(unresolved, list):
        for index, item in enumerate(unresolved, 1):
            if not isinstance(item, (str, dict)):
                errors.append(f"未决问题 {index} 必须是字符串或对象")
    return errors


def scalar(value: Any) -> str:
    if value is None or value == "":
        return "（空）"
    if isinstance(value, bool):
        return "是" if value else "否"
    return str(value).replace("\t", " ").replace("——", "，")


def item_title(item: dict[str, Any], index: int) -> str:
    """Choose a stable human-readable heading for a structured list item."""
    if item.get("chapter") not in (None, ""):
        return f"第{scalar(item['chapter'])}章"
    title = item.get("name") or item.get("title") or item.get("id")
    return scalar(title) if title not in (None, "") else f"第{index}项"


def render_value(value: Any, level: int = 2) -> list[str]:
    lines: list[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            if isinstance(child, (dict, list)):
                lines.extend([f"{'#' * min(level, 6)} {label(key)}", ""])
                lines.extend(render_value(child, level + 1))
            else:
                lines.append(f"- **{label(key)}**：{scalar(child)}")
        return lines
    if isinstance(value, list):
        for index, child in enumerate(value, 1):
            if isinstance(child, dict):
                lines.extend([f"{'#' * min(level, 6)} {item_title(child, index)}", ""])
                lines.extend(render_value(child, level + 1))
            else:
                lines.append(f"{index}. {scalar(child)}")
        if not value:
            lines.append("（无）")
        return lines
    lines.append(scalar(value))
    return lines


def render(path: Path, output: Path, layer: str) -> None:
    data = load(path)
    title = {"master_outline": "全书总纲", "volume_outline": "卷纲", "near_outline": "近纲", "chapter_outline": "章纲", "asset_plan": "叙事资产计划"}[layer]
    lines = [f"# {title}", ""] + render_value(data[layer])
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("validate")
    check.add_argument("--input", required=True)
    check.add_argument("--layer", required=True, choices=["master_outline", "volume_outline", "near_outline", "chapter_outline", "asset_plan"])
    check.add_argument("--reject-target", required=True)
    output = sub.add_parser("render")
    output.add_argument("--input", required=True)
    output.add_argument("--output", required=True)
    output.add_argument("--layer", required=True, choices=["master_outline", "volume_outline", "near_outline", "chapter_outline", "asset_plan"])
    args = parser.parse_args()
    if args.command == "validate":
        errors = validate(Path(args.input), args.layer)
        if errors:
            reason = "；".join(errors[:12])
            print(f'<WF_REJECT_UPSTREAM target="{args.reject_target}">[schema_invalid] {reason}</WF_REJECT_UPSTREAM>')
            return
        print(f"validated {args.input} as {args.layer}")
        return
    render(Path(args.input), Path(args.output), args.layer)
    print(f"rendered {args.input} -> {args.output}")


if __name__ == "__main__":
    main()
