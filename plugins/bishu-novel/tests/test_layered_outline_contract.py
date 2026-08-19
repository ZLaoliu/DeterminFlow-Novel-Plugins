from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


PLUGIN_ROOT = Path(__file__).resolve().parents[1]
RESOURCES = PLUGIN_ROOT / "resources"


def test_layered_workflows_have_independent_directors_and_outputs() -> None:
    expected = {
        "master-outline": ("novel-master-story-director", "outline/master_outline.md"),
        "volume-outline": ("novel-volume-story-director", "outline/volume_outline_v2.md"),
        "near-outline": ("novel-near-story-director", "outline/near_term_outline_v2.md"),
        "chapter-outline": ("novel-chapter-story-director", "chapter_outline.md"),
    }
    for workflow, (agent, output_marker) in expected.items():
        definition = json.loads(
            (RESOURCES / "workflows" / workflow / "definition.json").read_text(encoding="utf-8")
        )
        agents = {node.get("agent_type") for node in definition["nodes"] if node.get("node_type") == "agent"}
        assert agent in agents
        assert output_marker in json.dumps(definition, ensure_ascii=False)


def test_planning_validator_accepts_chapter_event_chain(tmp_path: Path) -> None:
    payload = {
        "chapter_outline": {
            "chapter_number": "0001",
            "purpose": "主角第一次主动争取资源",
            "beats": [
                {
                    "time": "清晨",
                    "protagonist_action": "主角前往集市寻找药材",
                    "intention": "解决眼前的伤势",
                    "trigger": "发现药材被对手垄断",
                    "thought": "不能继续等下去",
                    "choice": "提出交换情报",
                    "cost": "暴露自己的需求",
                    "result": "得到一次谈判机会",
                    "next_action": "进入对手的店铺",
                    "information_change": "确认药材被对手控制",
                    "character_change": "主角从被动等待转为主动谈判",
                    "hook": "对手可能追查主角的真实需求",
                    "foreshadowing": "交换的旧线索会牵出更大的资源网络",
                },
                {
                    "time": "午后",
                    "protagonist_action": "主角进入店铺谈判",
                    "intention": "换取药材",
                    "trigger": "对手提出附加条件",
                    "thought": "必须把代价控制在可承受范围",
                    "choice": "交出一条旧线索",
                    "cost": "失去一项安全信息",
                    "result": "换到半份药材并欠下人情",
                    "next_action": "追查剩余药材来源",
                    "information_change": "主角得知药材来自城外黑市",
                    "character_change": "主角开始接受以信息换资源",
                    "hook": "店主要求主角偿还人情",
                    "foreshadowing": "黑市来源连接到对手势力",
                },
            ],
            "ending_pressure": "对手开始追查主角交出的线索",
        }
    }
    path = tmp_path / "chapter_outline.json"
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    script = RESOURCES / "script-library" / "nvl" / "planning_post" / "planning_post.py"
    result = subprocess.run(
        [sys.executable, str(script), "validate", "--input", str(path), "--layer", "chapter_outline", "--reject-target", "agent_chapter"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "validated" in result.stdout


def test_planning_validator_rejects_near_event_without_time_progress(tmp_path: Path) -> None:
    payload = {
        "near_outline": {
            "volume_number": "1",
            "chapter_range": {"start": "0001", "end": "0002"},
            "phases": [
                {
                    "name": "进入冲突",
                    "purpose": "建立阶段矛盾",
                    "entry_state": "主角缺少资源",
                    "goal": "获得线索",
                    "obstacle": "对手封锁消息",
                    "choice": "冒险接触中间人",
                    "cost": "暴露行踪",
                    "result": "拿到半条线索",
                    "next_pressure": "对手开始追踪",
                    "events": [
                        {
                            "chapter": "0001",
                            "goal": "寻找中间人",
                            "conflict": "被人跟踪",
                            "choice": "改变接头地点",
                            "cost": "错过安全路线",
                            "result": "成功接头",
                            "hook": "中间人隐瞒了另一半消息",
                            "character_change": "主角开始主动设局",
                            "information_change": "确认线索来自敌方内部",
                            "foreshadowing": "接头地点留下标记",
                        }
                    ],
                },
                {
                    "name": "代价升级",
                    "purpose": "让线索带来新风险",
                    "entry_state": "主角拿到半条线索",
                    "goal": "摆脱追踪",
                    "obstacle": "对手封锁退路",
                    "choice": "向旧敌人求助",
                    "cost": "欠下人情",
                    "result": "暂时脱身",
                    "next_pressure": "旧敌人提出交易",
                    "events": [{"chapter": "0002", "goal": "脱身", "conflict": "追兵逼近", "choice": "求助", "cost": "欠债", "result": "脱身", "hook": "交易", "character_change": "关系改变", "information_change": "发现追兵身份", "foreshadowing": "交易条件", "time_advance": "当天夜里"}],
                },
            ],
        }
    }
    path = tmp_path / "near_outline.json"
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    script = RESOURCES / "script-library" / "nvl" / "planning_post" / "planning_post.py"
    result = subprocess.run(
        [sys.executable, str(script), "validate", "--input", str(path), "--layer", "near_outline", "--reject-target", "agent_near"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "WF_REJECT_UPSTREAM" in result.stdout
    assert "time_advance" in result.stdout
