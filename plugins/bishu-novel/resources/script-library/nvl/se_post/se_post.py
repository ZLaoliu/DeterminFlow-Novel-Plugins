#!/usr/bin/env python3
"""Normalize SE output into a readable storyboard and an execution contract."""

import argparse
import json
import os
from pathlib import Path


def render_field(value, max_len=120):
    text = "" if value is None else str(value)
    return text if len(text) <= max_len else text[:max_len] + "…"


def _beat(value, index):
    item = dict(value) if isinstance(value, dict) else {"action": str(value)}
    item.setdefault("beat_id", f"b{index:02d}")
    item.setdefault("time", "")
    item.setdefault("actor", item.get("protagonist") or "主角")
    item.setdefault("intention", item.get("goal") or "")
    item.setdefault("trigger", "")
    item.setdefault("choice", "")
    item.setdefault("cost", "")
    item.setdefault("result", item.get("outcome") or item.get("action") or "")
    item.setdefault("required_evidence", "")
    item["status"] = "planned"
    return item


def normalize(data, chapter):
    storyboard = data.get("storyboard", data) if isinstance(data, dict) else {}
    plot = storyboard.get("plot", {}) if isinstance(storyboard, dict) else {}
    narrative = storyboard.get("narrative", {}) if isinstance(storyboard, dict) else {}
    beats = plot.get("key_beats", []) if isinstance(plot, dict) else []
    if not isinstance(beats, list):
        beats = [beats]
    beats = [_beat(value, index) for index, value in enumerate(beats, 1)]
    if not beats:
        beats = [_beat({"action": plot.get("chapter_goal", "完成本章核心事件")}, 1)]
    assets = storyboard.get("asset_actions", data.get("asset_actions", [])) if isinstance(storyboard, dict) else []
    if not isinstance(assets, list):
        assets = []
    return {
        "chapter_id": str(chapter),
        "objective": str(plot.get("chapter_goal") or plot.get("objective") or "").strip(),
        "opening_state": str(plot.get("opening_state") or "").strip(),
        "core_conflict": str(plot.get("core_conflict") or "").strip(),
        "beats": beats,
        "reader_payoff": str(plot.get("reader_payoff") or narrative.get("reader_payoff") or "").strip(),
        "ending_pressure": str(plot.get("ending_pressure") or plot.get("suspense") or plot.get("hook_intent") or "").strip(),
        "asset_actions": assets,
        "source": "cache/se/se_output.json",
        "source_snapshot": data,
    }


def render_markdown(contract, source):
    chapter = contract["chapter_id"]
    storyboard = source.get("storyboard", source) if isinstance(source, dict) else {}
    char = storyboard.get("character", {}) if isinstance(storyboard, dict) else {}
    style = storyboard.get("style", {}) if isinstance(storyboard, dict) else {}
    narrative = storyboard.get("narrative", {}) if isinstance(storyboard, dict) else {}
    lines = [f"# 第{chapter}章 · 意图卡片", "", "## 一、执行契约", "",
             f"**本章目标**\n{render_field(contract['objective'])}", "",
             f"**核心冲突**\n{render_field(contract['core_conflict'])}", "", "**事件链**"]
    for beat in contract["beats"]:
        lines.extend([f"### {beat['beat_id']} · {render_field(beat.get('time') or '未定', 30)}", "",
                      f"- 行动者：{render_field(beat.get('actor'))}", f"- 行动：{render_field(beat.get('action'))}",
                      f"- 意图：{render_field(beat.get('intention'))}", f"- 触发：{render_field(beat.get('trigger'))}",
                      f"- 选择：{render_field(beat.get('choice'))}", f"- 代价：{render_field(beat.get('cost'))}",
                      f"- 结果：{render_field(beat.get('result'))}", ""])
    lines.extend(["**读者回报**", render_field(contract["reader_payoff"] or "未填写"), "",
                  "**章末压力**", render_field(contract["ending_pressure"] or "未填写"), "", "---", "",
                  "## 二、人物导演", ""])
    for move in char.get("relationship_moves", []) if isinstance(char, dict) else []:
        if isinstance(move, dict):
            lines.append(f"- {move.get('pair', '未命名关系')}：{render_field(move.get('change', ''))}")
    lines.extend(["", "## 三、叙事导演", "", f"- 技法：{render_field(narrative.get('technique', ''))}", "",
                  "## 四、风格导演", "", f"- 节奏：{render_field(style.get('rhythm', ''))}", "",
                  "## 五、资产动作", ""])
    if contract["asset_actions"]:
        for action in contract["asset_actions"]:
            if isinstance(action, dict):
                lines.append(f"- {render_field(action.get('action', 'plan'))}：{render_field(action.get('asset_id', action.get('name', '')))}")
            else:
                lines.append(f"- {render_field(action)}")
    else:
        lines.append("- 本章无已登记资产动作")
    return "\n".join(lines).rstrip() + "\n"


def main():
    parser = argparse.ArgumentParser(description="SE JSON → storyboard.md + storyboard_final.md")
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--final-output", default="", help="执行契约 Markdown 路径；为空时使用 output 同目录 storyboard_final.md")
    args = parser.parse_args()
    with open(args.input, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    chapter = Path(args.output).parent.name or "?"
    contract = normalize(data, chapter)
    os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as handle:
        handle.write(render_markdown(contract, data))
    final_output = args.final_output or os.path.join(os.path.dirname(args.output), "storyboard_final.md")
    with open(final_output, "w", encoding="utf-8") as handle:
        handle.write(render_markdown(contract, data))
    with open(os.path.join(os.path.dirname(final_output), "storyboard_final.json"), "w", encoding="utf-8") as handle:
        json.dump(contract, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(f"[OK] {args.input} → {args.output}, {final_output}")


if __name__ == "__main__":
    main()
