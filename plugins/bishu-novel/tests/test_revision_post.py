from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest


PLUGIN_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = PLUGIN_ROOT / "resources" / "script-library" / "nvl" / "revision_post" / "revision_post.py"


def _load():
    spec = importlib.util.spec_from_file_location("revision_post_test", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _write(path: Path, value, *, raw: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value if raw else json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _prepare(tmp_path: Path, monkeypatch):
    revision = _load()
    monkeypatch.chdir(tmp_path)
    _write(tmp_path / "world/world_bible.json", {"core": "old"})
    _write(tmp_path / "meta/world_foundation.md", "# 世界观\n旧设定\n", raw=True)
    _write(tmp_path / "archive/assets.json", [])
    _write(tmp_path / "archive/asset_events.json", [])
    _write(tmp_path / "cache/revision/revision_request.json", {
        "request_id": "revreq_test",
        "mode": "card",
        "stage": "worldview",
        "target_fingerprint": "target_test",
    })
    revision.prepare("worldview")
    manifest = json.loads((tmp_path / revision.MANIFEST_PATH).read_text(encoding="utf-8"))
    files = {item["path"]: item for item in manifest["files"]}
    return revision, files


def _plan(revision, files, patches, **extra):
    plan = {
        "request_id": "revreq_test",
        "target_fingerprint": "target_test",
        "mode": "card",
        "stage": "worldview",
        "summary": "test",
        "patches": patches,
        "asset_updates": [],
        "conflicts": [],
        "alignment_report": {"checked_files": list(files), "updated_files": [p["path"] for p in patches], "unchanged_files": []},
    }
    plan.update(extra)
    return plan


def _paired_patches(files, *, json_value="new", markdown_content="新设定"):
    return [
        {
            "path": "world/world_bible.json",
            "expected_sha256": files["world/world_bible.json"]["sha256"],
            "operation": "replace_json_pointer",
            "selector": {"json_pointer": "/core"},
            "value": json_value,
            "reason": "同步权威源",
        },
        {
            "path": "meta/world_foundation.md",
            "expected_sha256": files["meta/world_foundation.md"]["sha256"],
            "operation": "replace_markdown_section",
            "selector": {"heading_path": ["世界观"]},
            "content": markdown_content,
            "reason": "同步阅读副本",
        },
    ]


def test_revision_rejects_workspace_escape_and_stale_hash(tmp_path, monkeypatch):
    revision, files = _prepare(tmp_path, monkeypatch)
    bad_path = _plan(revision, files, [{
        "path": "../outside.json", "expected_sha256": "x", "operation": "replace_text",
        "selector": {"old": "x"}, "content": "y", "reason": "bad",
    }])
    _write(tmp_path / revision.PLAN_PATH, {"revision_plan": bad_path})
    with pytest.raises(ValueError, match="清单外文件"):
        revision.validate()

    stale = _plan(revision, files, _paired_patches(files))
    stale["patches"][0]["expected_sha256"] = "0" * 64
    _write(tmp_path / revision.PLAN_PATH, {"revision_plan": stale})
    with pytest.raises(ValueError, match="expected_sha256"):
        revision.validate()


def test_revision_applies_json_pointer_and_markdown_heading_atomically(tmp_path, monkeypatch):
    revision, files = _prepare(tmp_path, monkeypatch)
    plan = _plan(revision, files, _paired_patches(files))
    _write(tmp_path / revision.PLAN_PATH, {"revision_plan": plan})
    revision.apply()
    assert json.loads((tmp_path / "world/world_bible.json").read_text(encoding="utf-8"))["core"] == "new"
    assert "新设定" in (tmp_path / "meta/world_foundation.md").read_text(encoding="utf-8")
    result = json.loads((tmp_path / revision.RESULT_PATH).read_text(encoding="utf-8"))
    assert result["request_id"] == "revreq_test"


def test_revision_rejects_direct_asset_patch_and_requires_real_change(tmp_path, monkeypatch):
    revision, files = _prepare(tmp_path, monkeypatch)
    direct = _plan(revision, files, _paired_patches(files))
    direct["patches"].append({
        "path": "archive/assets.json", "expected_sha256": files["archive/assets.json"]["sha256"],
        "operation": "replace_text", "selector": {"old": "[]"}, "content": "[]", "reason": "bad",
    })
    _write(tmp_path / revision.PLAN_PATH, {"revision_plan": direct})
    with pytest.raises(ValueError, match="叙事资产账本"):
        revision.validate()

    unchanged = _plan(revision, files, _paired_patches(files, json_value="old", markdown_content="旧设定"))
    _write(tmp_path / revision.PLAN_PATH, {"revision_plan": unchanged})
    with pytest.raises(ValueError, match="实际变化"):
        revision.apply()


def test_revision_asset_update_checks_versions_and_appends_event(tmp_path, monkeypatch):
    revision, files = _prepare(tmp_path, monkeypatch)
    _write(tmp_path / "archive/assets.json", [{"id": "asset_hook_1", "name": "旧线索", "version": 1}])
    revision.prepare("worldview")
    manifest = json.loads((tmp_path / revision.MANIFEST_PATH).read_text(encoding="utf-8"))
    files = {item["path"]: item for item in manifest["files"]}
    patches = _paired_patches(files)
    plan = _plan(
        revision,
        files,
        patches,
        assets_sha256=files["archive/assets.json"]["sha256"],
        asset_events_sha256=files["archive/asset_events.json"]["sha256"],
        asset_updates=[{"asset_id": "asset_hook_1", "changes": {"name": "新线索"}, "reason": "用户指定"}],
    )
    _write(tmp_path / revision.PLAN_PATH, {"revision_plan": plan})
    revision.apply()
    assets = json.loads((tmp_path / "archive/assets.json").read_text(encoding="utf-8"))
    events = json.loads((tmp_path / "archive/asset_events.json").read_text(encoding="utf-8"))
    assert assets[0]["name"] == "新线索"
    assert assets[0]["version"] == 2
    assert events[0]["action"] == "revision_update"


def test_chapter_body_context_only_includes_target_chapter(tmp_path, monkeypatch):
    revision = _load()
    monkeypatch.chdir(tmp_path)
    _write(tmp_path / "story/0001/chapter.md", "第一章正文\n", raw=True)
    _write(tmp_path / "story/0001/chapter_outline.md", "# 第一章章纲\n", raw=True)
    _write(tmp_path / "story/0002/chapter.md", "第二章正文\n", raw=True)
    _write(tmp_path / "story/0002/chapter_outline.md", "# 第二章章纲\n", raw=True)
    _write(tmp_path / "cache/revision/revision_request.json", {
        "request_id": "revreq_chapter_body",
        "mode": "card",
        "stage": "chapters",
        "target_fingerprint": "target_chapter_body",
        "target": {
            "source_id": "001_开端",
            "logical_role": "chapter_body",
            "section_path": ["1", "正文"],
        },
    })

    revision.prepare("chapters")

    manifest = json.loads((tmp_path / revision.MANIFEST_PATH).read_text(encoding="utf-8"))
    paths = {item["path"] for item in manifest["files"]}
    assert "story/0001/chapter.md" in paths
    assert "story/0002/chapter.md" not in paths
    assert "story/0001/chapter_outline.md" in paths
    assert "story/0002/chapter_outline.md" in paths


def test_chapter_card_rejects_patch_to_another_chapter(tmp_path, monkeypatch):
    revision = _load()
    monkeypatch.chdir(tmp_path)
    _write(tmp_path / "story/0001/chapter.md", "第一章正文\n", raw=True)
    _write(tmp_path / "story/0002/chapter_outline.md", "第二章章纲\n", raw=True)
    _write(tmp_path / "cache/revision/revision_request.json", {
        "request_id": "revreq_scope",
        "mode": "card",
        "stage": "chapters",
        "target_fingerprint": "target_scope",
        "target": {"source_id": "001_开端", "logical_role": "chapter_body", "section_path": ["1", "正文"]},
    })
    revision.prepare("chapters")
    manifest = json.loads((tmp_path / revision.MANIFEST_PATH).read_text(encoding="utf-8"))
    files = {item["path"]: item for item in manifest["files"]}
    plan = {
        "request_id": "revreq_scope", "target_fingerprint": "target_scope", "mode": "card", "stage": "chapters",
        "patches": [{
            "path": "story/0002/chapter_outline.md", "expected_sha256": files["story/0002/chapter_outline.md"]["sha256"],
            "operation": "replace_text", "selector": {"old": "第二章章纲"}, "content": "越界", "reason": "bad",
        }],
        "asset_updates": [], "conflicts": [],
        "alignment_report": {"checked_files": list(files), "updated_files": ["story/0002/chapter_outline.md"], "unchanged_files": []},
    }
    _write(tmp_path / revision.PLAN_PATH, {"revision_plan": plan})
    with pytest.raises(ValueError, match="越界"):
        revision.validate()
