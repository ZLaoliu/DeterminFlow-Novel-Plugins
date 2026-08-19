from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


PLUGIN_ROOT = Path(__file__).resolve().parents[1]
CHARACTER_ROOT = PLUGIN_ROOT / "resources" / "workflows" / "character"
VALIDATOR = CHARACTER_ROOT / "script" / "validate_characters.py"
EXTRACTOR = CHARACTER_ROOT / "script" / "extract_names.py"
RENDERER = PLUGIN_ROOT / "resources" / "script-library" / "nvl" / "json_to_md" / "json_to_md.py"


def _skeleton() -> dict:
    def character(cid: str, name: str, tier: str) -> dict:
        return {
            "character_id": cid,
            "name": name,
            "true_name": name,
            "aliases": [],
            "importance_tier": tier,
            "role": "叙事角色",
            "story_function": "推动冲突",
            "reader_function": "提供期待",
            "conflict_interface": "与主线冲突相连",
            "resource_or_leverage": "掌握一项资源",
            "failure_consequence": "局势恶化",
            "appearance_priority": "高",
            "lifecycle": "持续",
            "user_locked_fields": [],
            "source": "user",
            "gender": "未设定性别",
            "age": "成年",
            "essence": "有明确行动方向的角色",
            "world_position": {},
            "world_anchor": {},
            "relationships": [],
        }

    protagonist = character("char_protagonist", "林川", "core")
    rival = character("char_rival", "沈砚", "long")
    phase = character("char_phase_01", "关隘守将", "phase")
    scene = character("char_scene_01", "报信人", "scene")
    protagonist["relationships"] = [{
        "target_id": rival["character_id"],
        "nature": "竞争",
        "meaning_to_character": "迫使主角成长",
        "hidden_tension": "双方目标并不完全相反",
        "default_attitude": "戒备",
    }]
    return {"schema_version": "2.0", "characters": [protagonist, rival, phase, scene]}


def _run_validator(tmp_path: Path, schema: str, payload: dict, **extra: str) -> subprocess.CompletedProcess[str]:
    target = tmp_path / f"{schema}.json"
    target.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    args = [sys.executable, str(VALIDATOR), "--file", str(target), "--schema", schema, "--reject-target", "agent_test"]
    for key, value in extra.items():
        args.extend([f"--{key.replace('_', '-')}", value])
    return subprocess.run(args, capture_output=True, text=True, check=False)


def test_layered_skeleton_and_beliefs_require_stable_ids_and_full_coverage(tmp_path: Path) -> None:
    skeleton = _skeleton()
    skeleton_path = tmp_path / "skeleton.json"
    skeleton_path.write_text(json.dumps(skeleton, ensure_ascii=False), encoding="utf-8")

    valid = _run_validator(tmp_path, "skeleton", skeleton)
    assert valid.returncode == 0
    assert "WF_REJECT_UPSTREAM" not in valid.stdout

    beliefs = {
        "beliefs": [
            {
                "character_id": c["character_id"],
                "character": c["name"],
                "belief": "规则会留下代价",
                "belief_source": "曾经的选择",
                "supported_by_world": "世界规则确实运行",
                "blind_spot": "忽视了关系",
                "contradictory_evidence": "有人付出后得到回报",
                "change_trigger": "亲眼看见反例",
            }
            for c in skeleton["characters"]
        ]
    }
    belief_path = tmp_path / "beliefs.json"
    belief_path.write_text(json.dumps(beliefs, ensure_ascii=False), encoding="utf-8")
    checked = subprocess.run(
        [sys.executable, str(VALIDATOR), "--file", str(belief_path), "--schema", "beliefs",
         "--skeleton", str(skeleton_path), "--reject-target", "agent_test"],
        capture_output=True, text=True, check=False,
    )
    assert "WF_REJECT_UPSTREAM" not in checked.stdout

    incomplete = {"beliefs": beliefs["beliefs"][:-1]}
    rejected = _run_validator(tmp_path, "beliefs", incomplete, skeleton=str(skeleton_path))
    assert "beliefs 缺少角色" in rejected.stdout

    by_name = json.loads(json.dumps(skeleton, ensure_ascii=False))
    by_name["characters"][0]["relationships"] = [{"target": "沈砚"}]
    rejected_relation = _run_validator(tmp_path, "skeleton", by_name)
    assert "必须使用 target_id" in rejected_relation.stdout


def test_deep_contract_matches_skeleton_and_extractor_only_selects_long_lived(tmp_path: Path) -> None:
    skeleton = _skeleton()
    skeleton_path = tmp_path / "skeleton.json"
    skeleton_path.write_text(json.dumps(skeleton, ensure_ascii=False), encoding="utf-8")
    deep = {
        "schema_version": "2.0",
        "character_id": "char_protagonist",
        "name": "林川",
        "importance_tier": "core",
        "external_goal": "夺回失物",
        "internal_need": "学会信任",
        "resources": ["线索"],
        "constraints": ["时间有限"],
        "decision_policy": "先验证再冒险",
        "failure_mode": "固守旧法",
        "adaptation_pattern": "记录失败并换策略",
        "choice_cost": "失去安全",
        "stance_change_trigger": "盟友付出代价",
        "action_loop": {"trigger": "发现线索", "attempt": "追查", "payoff": "得到方向", "cost": "暴露位置", "failure_feedback": "线索中断", "next_pressure": "对手逼近"},
    }
    deep_path = tmp_path / "deep.json"
    deep_path.write_text(json.dumps(deep, ensure_ascii=False), encoding="utf-8")
    checked = subprocess.run(
        [sys.executable, str(VALIDATOR), "--file", str(deep_path), "--schema", "deep",
         "--skeleton", str(skeleton_path), "--reject-target", "agent_test"],
        capture_output=True, text=True, check=False,
    )
    assert "WF_REJECT_UPSTREAM" not in checked.stdout

    result = subprocess.run([sys.executable, str(EXTRACTOR), "--file", str(skeleton_path)], capture_output=True, text=True, check=False)
    assert result.returncode == 0
    assert '<WF_VAR>character_ids:["char_protagonist", "char_rival"]</WF_VAR>' in result.stdout
    assert "char_phase_01" not in result.stdout
    assert "char_scene_01" not in result.stdout

    added = subprocess.run(
        [sys.executable, str(EXTRACTOR), "--file", str(skeleton_path), "--mode", "add_character",
         "--existing-ids", '["char_protagonist", "char_rival", "char_phase_01"]'],
        capture_output=True, text=True, check=False,
    )
    assert '<WF_VAR>character_ids:[]</WF_VAR>' in added.stdout
    targeted = subprocess.run(
        [sys.executable, str(EXTRACTOR), "--file", str(skeleton_path), "--mode", "refine_character", "--target-ids", "char_rival"],
        capture_output=True, text=True, check=False,
    )
    assert '<WF_VAR>character_ids:["char_rival"]</WF_VAR>' in targeted.stdout


def test_renderer_reads_stable_id_file_and_legacy_name_fallback(tmp_path: Path) -> None:
    book = tmp_path / "book"
    cache = book / "cache" / "character"
    (cache / "deep").mkdir(parents=True)
    (book / "meta").mkdir()
    skeleton = _skeleton()
    (cache / "skeleton.json").write_text(json.dumps(skeleton, ensure_ascii=False), encoding="utf-8")
    (cache / "beliefs.json").write_text(json.dumps({"beliefs": []}, ensure_ascii=False), encoding="utf-8")
    (cache / "deep" / "char_protagonist.json").write_text(json.dumps({"character_id": "char_protagonist", "action_loop": "稳定 ID 文件"}, ensure_ascii=False), encoding="utf-8")
    (cache / "沈砚_deep.json").write_text(json.dumps({"character_id": "char_rival", "action_loop": "旧名称文件"}, ensure_ascii=False), encoding="utf-8")
    output = book / "meta" / "character_profiles.md"
    result = subprocess.run([sys.executable, str(RENDERER), "--mode", "character", "--book-dir", str(book), "--output", str(output)], capture_output=True, text=True, check=False)
    assert result.returncode == 0
    text = output.read_text(encoding="utf-8")
    assert "稳定 ID 文件" in text
    assert "旧名称文件" in text
    assert "林川" in text and "关隘守将" in text
