from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path


PLUGIN_ROOT = Path(__file__).resolve().parents[1]
LOCAL_ARCHIVE = PLUGIN_ROOT / "resources" / "script-library" / "nvl" / "local_archive" / "local_archive.py"
PLANNING_POST = PLUGIN_ROOT / "resources" / "script-library" / "nvl" / "planning_post" / "planning_post.py"


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _write(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


def test_asset_plan_merge_is_idempotent(tmp_path, monkeypatch) -> None:
    archive = _load(LOCAL_ARCHIVE, "local_archive_merge")
    monkeypatch.chdir(tmp_path)
    plan = {
        "asset_plan": {
            "chapter": "0001",
            "registrations": [{
                "type": "hook",
                "name": "旧钥匙来历",
                "description": "主角得到一把无法解释的旧钥匙",
                "importance": "major",
                "scope": "book",
                "single_use": False,
            }],
            "actions": [{"name": "旧钥匙来历", "action": "plant", "reason": "首次展示"}],
            "unresolved": [],
        }
    }
    _write(tmp_path / "story/0001/asset_plan.json", plan)
    archive._merge_asset_plan("story/0001/asset_plan.json", "0001")
    first_assets = json.loads((tmp_path / "archive/assets.json").read_text(encoding="utf-8"))
    first_events = json.loads((tmp_path / "archive/asset_events.json").read_text(encoding="utf-8"))
    archive._merge_asset_plan("story/0001/asset_plan.json", "0001")
    second_assets = json.loads((tmp_path / "archive/assets.json").read_text(encoding="utf-8"))
    second_events = json.loads((tmp_path / "archive/asset_events.json").read_text(encoding="utf-8"))
    assert [item["id"] for item in first_assets] == ["asset_hook_0001"]
    assert second_assets == first_assets
    assert second_events == first_events


def test_post_hoc_consumes_once_and_decrements_counted_ability_once(tmp_path, monkeypatch) -> None:
    archive = _load(LOCAL_ARCHIVE, "local_archive_post_hoc")
    monkeypatch.chdir(tmp_path)
    _write(tmp_path / "archive/assets.json", [
        {"id": "asset_item_0001", "type": "item", "name": "一次性药剂", "description": "药剂", "status": "active", "single_use": True, "uses_total": 1, "uses_remaining": 1, "version": 1},
        {"id": "asset_ability_0001", "type": "ability", "name": "三次秘术", "description": "可用三次", "status": "active", "single_use": False, "uses_total": 3, "uses_remaining": 3, "version": 1},
    ])
    _write(tmp_path / "archive/asset_events.json", [])
    _write(tmp_path / "cache/observer/obs_output.json", {"character_diff": {}, "asset_candidates": []})
    result = {
        "world_rulings": {"entries": []},
        "story_confirmed": {"landed": [], "missed": [], "deviated": [], "unplanned": []},
        "new_hooks": [],
        "new_debts": [],
        "asset_reconciliation": {"new_assets": [], "changes": [
            {"asset_id": "asset_item_0001", "action": "consume", "evidence": "正文第1段", "event_id": "fact:0001:item"},
            {"asset_id": "asset_ability_0001", "action": "use", "count": 1, "evidence": "正文第2段", "event_id": "fact:0001:ability"},
        ]},
    }
    _write(tmp_path / "cache/arbiter/arb_output.json", result)
    args = argparse.Namespace(chapter="0001")
    archive._post_hoc(args)
    archive._post_hoc(args)
    assets = {item["id"]: item for item in json.loads((tmp_path / "archive/assets.json").read_text(encoding="utf-8"))}
    events = json.loads((tmp_path / "archive/asset_events.json").read_text(encoding="utf-8"))
    assert assets["asset_item_0001"]["status"] == "spent"
    assert assets["asset_item_0001"]["uses_remaining"] == 0
    assert assets["asset_ability_0001"]["uses_remaining"] == 2
    assert len([event for event in events if event["event_id"].startswith("fact:0001:")]) == 2


def test_asset_plan_validator_rejects_unknown_action(tmp_path) -> None:
    planning = _load(PLANNING_POST, "planning_post_assets")
    path = tmp_path / "asset_plan.json"
    _write(path, {"asset_plan": {"chapter": "0001", "registrations": [], "actions": [{"asset_id": "asset_hook_0001", "action": "invent"}], "unresolved": []}})
    errors = planning.validate(path, "asset_plan")
    assert any("不受支持" in error for error in errors)


def test_asset_plan_resolves_migrated_legacy_id_on_later_run(tmp_path, monkeypatch) -> None:
    archive = _load(LOCAL_ARCHIVE, "local_archive_legacy_alias")
    monkeypatch.chdir(tmp_path)
    _write(tmp_path / "archive/assets.json", [{
        "id": "asset_hook_0001",
        "legacy_ids": ["old-hook-1"],
        "type": "hook",
        "name": "旧线索",
        "description": "已登记的线索",
        "status": "active",
        "version": 1,
    }])
    _write(tmp_path / "archive/asset_events.json", [])
    _write(tmp_path / "story/0002/asset_plan.json", {
        "asset_plan": {
            "chapter": "0002",
            "registrations": [],
            "actions": [{"asset_id": "old-hook-1", "action": "reveal"}],
            "unresolved": [],
        }
    })
    archive._merge_asset_plan("story/0002/asset_plan.json", "0002")
    plan = json.loads((tmp_path / "story/0002/asset_plan.json").read_text(encoding="utf-8"))
    assert plan["asset_plan"]["actions"][0]["asset_id"] == "asset_hook_0001"


def test_asset_plan_validator_rejects_invalid_use_count(tmp_path) -> None:
    planning = _load(PLANNING_POST, "planning_post_asset_count")
    path = tmp_path / "asset_plan.json"
    _write(path, {"asset_plan": {"chapter": "0001", "registrations": [], "actions": [{"asset_id": "asset_ability_0001", "action": "use", "count": 0}], "unresolved": []}})
    errors = planning.validate(path, "asset_plan")
    assert any("count 必须是正整数" in error for error in errors)


def test_asset_plan_validator_rejects_invalid_remaining_count(tmp_path) -> None:
    planning = _load(PLANNING_POST, "planning_post_asset_remaining")
    path = tmp_path / "asset_plan.json"
    _write(path, {"asset_plan": {"chapter": "0001", "registrations": [{
        "type": "ability", "name": "秘术", "description": "可计数能力",
        "importance": "major", "uses_total": 3, "uses_remaining": "三",
    }], "actions": [], "unresolved": []}})
    errors = planning.validate(path, "asset_plan")
    assert any("uses_remaining 必须是非负整数" in error for error in errors)


def test_asset_plan_validator_rejects_duplicate_planned_consumption(tmp_path) -> None:
    planning = _load(PLANNING_POST, "planning_post_asset_duplicate")
    path = tmp_path / "asset_plan.json"
    _write(path, {"asset_plan": {"chapter": "0001", "registrations": [], "actions": [
        {"asset_id": "asset_item_0001", "action": "use", "count": 1},
        {"asset_id": "asset_item_0001", "action": "consume", "count": 1},
    ], "unresolved": []}})
    errors = planning.validate(path, "asset_plan")
    assert any("重复消耗同一资产" in error for error in errors)


def test_planning_rerun_does_not_restore_post_hoc_remaining_count(tmp_path, monkeypatch) -> None:
    archive = _load(LOCAL_ARCHIVE, "local_archive_plan_runtime_state")
    monkeypatch.chdir(tmp_path)
    _write(tmp_path / "archive/assets.json", [{
        "id": "asset_ability_0001", "type": "ability", "name": "三次秘术",
        "description": "可用三次", "status": "active", "single_use": False,
        "uses_total": 3, "uses_remaining": 2, "version": 2,
    }])
    _write(tmp_path / "archive/asset_events.json", [])
    _write(tmp_path / "story/0002/asset_plan.json", {"asset_plan": {
        "chapter": "0002", "registrations": [{
            "type": "ability", "name": "三次秘术", "description": "可用三次",
            "importance": "major", "uses_total": 3, "uses_remaining": 3,
        }], "actions": [], "unresolved": [],
    }})
    archive._merge_asset_plan("story/0002/asset_plan.json", "0002")
    assets = json.loads((tmp_path / "archive/assets.json").read_text(encoding="utf-8"))
    assert assets[0]["uses_remaining"] == 2
