import json

import pytest

from evoontology import TrajectoryStore
from scripts.trajectory_usage import report, summarize


def test_task_coverage_is_distinct_from_call_volume():
    row = {
        "ontology_version": "v0",
        "split": "construction",
        "question": "raw request",
        "semantic_calls": [{"result": "private"}, {}],
        "native_tool_calls": [{"result_truncated": True}],
        "task_status": "completed",
        "tool_calls": [{"category": "semantic"}],
    }
    result = summarize(
        [row, {"ontology_version": "v0", "split": "construction", "task_status": "failed"}]
    )
    assert result == [
        {
            "version": "v0",
            "split": "construction",
            "tasks": 2,
            "completed": 1,
            "with_semantic_calls": 1,
            "with_native_calls": 1,
            "semantic_calls": 2,
            "native_calls": 1,
            "truncated_native_results": 1,
        }
    ]
    assert "private" not in json.dumps(result)


def test_splits_and_versions_stay_separate():
    result = summarize(
        [
            {
                "split": s,
                "ontology_version": v,
                "status": "completed",
                "tool_calls": [{"category": "native"}],
            }
            for v, s in [("v1", "test"), ("v0", "train"), ("v0", "test")]
        ]
    )
    assert [(r["version"], r["split"]) for r in result] == [
        ("v0", "test"),
        ("v0", "train"),
        ("v1", "test"),
    ]
    assert all(r["native_calls"] == r["completed"] == 1 for r in result)


def test_checkpoint_does_not_fall_back_to_the_entire_store(tmp_path):
    store = TrajectoryStore(tmp_path)
    for i in (1, 2):
        store.append({"task_id": f"t{i}"}, recorded_at=f"2026-01-0{i}T00:00:00+00:00")
    assert report(tmp_path, "t1")[0]["tasks"] == 1
    assert report(tmp_path, "t2") == []
    with pytest.raises(FileNotFoundError):
        report(tmp_path, "missing")


def test_absent_store_is_not_created(tmp_path):
    with pytest.raises(FileNotFoundError):
        report(tmp_path)
    assert not (tmp_path / "trajectories").exists()
