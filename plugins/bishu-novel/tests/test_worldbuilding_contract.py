from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


PLUGIN_ROOT = Path(__file__).resolve().parents[1]
BUILD_ROOT = PLUGIN_ROOT / "resources" / "workflows" / "build"
STORY_ROOT = PLUGIN_ROOT / "resources" / "workflows" / "story-plan"
STYLE_ROOT = PLUGIN_ROOT / "resources" / "workflows" / "style"


def test_build_uses_confirmed_brief_parallel_modules_and_canonical_bible() -> None:
    definition = json.loads((BUILD_ROOT / "definition.json").read_text(encoding="utf-8"))
    variables = {item["key"]: item for item in definition["variables"]}
    assert variables["creative_brief"]["required"] is True

    gateways = {item["id"]: item for item in definition["gateways"]}
    fork = gateways["gateway_world_modules"]
    assert fork["gateway_type"] == "parallel"
    assert fork["converge_gateway_id"] == "gateway_world_modules_done"

    branch_targets = {
        edge["target"]
        for edge in definition["edges"]
        if edge["source"] == "gateway_world_modules"
    }
    assert branch_targets == {
        "agent_stage_map",
        "agent_factions_resources",
        "agent_history_culture",
        "agent_life_costs",
        "agent_information_mysteries",
    }

    nodes = {item["id"]: item for item in definition["nodes"]}
    assert nodes["agent_world_bible"]["output_file_path"] == "world/world_bible.json"
    assert nodes["validate_world_bible"]["enable_reject_upstream"] is True
    assert nodes["render_world_bible"]["node_params"]["script_args"].startswith(
        "--input world/world_bible.json"
    )


def test_core_validator_accepts_complete_contract_and_rejects_placeholders(tmp_path: Path) -> None:
    validator = BUILD_ROOT / "script" / "validate_worldview.py"
    contract = {
        "core_selling_point": "反向读取被删除记忆",
        "reader_promise": "持续破解记忆谜团并完成身份跃迁",
        "protagonist_start": "底层夜班陪练",
        "core_desire": "找回妹妹被删去的记忆",
        "initial_predicament": "无资源且被机构监控",
        "golden_finger_cycle": "接触残留、读取碎片、承担反噬、换取线索",
        "growth_route": "情报能力、行动能力、组织影响力递进",
        "power_ceiling": "只能读取真实存在过的记忆，不能制造记忆",
        "target_length": "120万字左右",
        "platform_tendency": "男频长篇连载",
        "pace_density": "每三章一次阶段反馈",
        "story_drive": "悬疑驱动为主，升级与轻经营为辅",
    }
    body = {
        "essence": "被删除的记忆仍会留下可追索的回声",
        "creative_contract": contract,
        "world_rules": {
            "power_system": {"source": "记忆残留", "access": "接触遗留物", "tiers": [{"name": "回声", "capability": "读取片段", "threshold": "接触", "cost": "短暂失忆", "visible_change": "耳鸣"}], "hard_rules": [{"rule": "不能制造记忆", "cost": "反噬", "boundary": "只读真实残留"}], "ceiling": "只能读取真实存在过的记忆"},
            "enforcement": "机构审查与能力反噬共同执行",
            "protagonist_access": "底层陪练只能接触低级残留",
            "scarce_resources": [{"resource": "遗留物", "source": "旧案现场", "use": "读取线索", "scarcity": "会被机构回收", "controller": "档案机构"}],
        },
        "world_pressure_points": [{"source": "信息争夺", "pressure": "机构追捕", "choice_space": "暴露能力或失去线索", "consequence": "获得真相但身份升级"}],
        "writer_constraints": ["不得无代价读心"],
    }
    target = tmp_path / "core.json"
    target.write_text(json.dumps({"core_engine": body}, ensure_ascii=False), encoding="utf-8")

    ok = subprocess.run(
        [sys.executable, str(validator), "--file", str(target), "--schema", "core_engine", "--reject-target", "agent_core_engine"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert ok.returncode == 0
    assert "WF_REJECT_UPSTREAM" not in ok.stdout

    body["creative_contract"]["reader_promise"] = "待定"
    target.write_text(json.dumps({"core_engine": body}, ensure_ascii=False), encoding="utf-8")
    rejected = subprocess.run(
        [sys.executable, str(validator), "--file", str(target), "--schema", "core_engine", "--reject-target", "agent_core_engine"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert '<WF_REJECT_UPSTREAM target="agent_core_engine">' in rejected.stdout
    assert "reader_promise" in rejected.stdout


def test_renderer_reads_only_canonical_world_bible(tmp_path: Path) -> None:
    renderer = BUILD_ROOT / "script" / "render_worldview.py"
    source = tmp_path / "world_bible.json"
    output = tmp_path / "world_foundation.md"
    source.write_text(
        json.dumps(
            {"world_bible": {"essence": "记忆有价", "cross_module_rules": ["读取必付代价"]}},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    result = subprocess.run(
        [sys.executable, str(renderer), "--input", str(source), "--output", str(output), "--title", "世界观基础"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    rendered = output.read_text(encoding="utf-8")
    assert "# 世界观基础" in rendered
    assert "## 核心定调" in rendered
    assert "读取必付代价" in rendered


def test_story_plan_and_style_are_separate_contracts() -> None:
    story = json.loads((STORY_ROOT / "definition.json").read_text(encoding="utf-8"))
    style = json.loads((STYLE_ROOT / "definition.json").read_text(encoding="utf-8"))
    story_agents = {node.get("agent_type") for node in story["nodes"] if node.get("node_type") == "agent"}
    style_agents = {node.get("agent_type") for node in style["nodes"] if node.get("node_type") == "agent"}
    assert story_agents == {"novel-story-planner"}
    assert style_agents == {"novel-style-profiler"}
    assert "style_direction" in {item["key"] for item in style["variables"]}
    assert "style_skill_context" in {item["key"] for item in style["variables"]}
    assert "style" not in story["nodes"][1]["first_message"]
