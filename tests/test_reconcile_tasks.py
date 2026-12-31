import json
import sys

import pytest

from evoontology.workflow import ProjectWorkflow
from scripts.reconcile_tasks import main, reconcile


def save(root, directory, key, **changes):
    path = root / directory / (key + ".json")
    path.parent.mkdir(exist_ok=True)
    base = {"task_id": key, "task_status": "completed", "final_answer": "sensitive"}
    path.write_text(json.dumps({**base, **changes}))
    return path


def test_completed_failed_and_interrupted_are_checked(tmp_path):
    for status in ("completed", "failed", "interrupted"):
        save(tmp_path, "tasks", status, task_status=status)
        save(tmp_path, "trajectories", status, task_status=status)
    save(tmp_path, "tasks", "active", task_status="running")
    save(tmp_path, "trajectories", "benchmark")
    assert reconcile(tmp_path) == {"matched": 3, "running": 1, "findings": []}


def test_detect_crash_between_append_and_task_update(tmp_path):
    task = save(tmp_path, "tasks", "a", task_status="running", native_tool_calls=[{"error": False}])
    running = task.read_bytes()
    ProjectWorkflow(tmp_path).finish_task("a", "result")
    assert reconcile(tmp_path)["matched"] == 1
    task.write_bytes(running)
    assert reconcile(tmp_path)["findings"] == [{"task_id": "a", "issue": "running_with_trajectory"}]
    assert task.read_bytes() == running


def test_command_reports_only_ids_and_categories(tmp_path, capsys, monkeypatch):
    for key in "abcde":
        save(tmp_path, "tasks", key, final_answer=True)
    save(tmp_path, "trajectories", "b", final_answer=1)
    save(tmp_path, "trajectories", "c", task_id="wrong")
    save(tmp_path, "tasks", "d").write_text("{")
    save(tmp_path, "tasks", "e", task_status="unknown")
    monkeypatch.setattr(sys, "argv", ["audit", str(tmp_path)])
    assert main() == 1
    result = capsys.readouterr().out
    assert "sensitive" not in result
    assert [item["issue"] for item in json.loads(result)["findings"]] == [
        "missing_trajectory",
        "different_records",
        "unreadable_or_misidentified_record",
        "unreadable_or_misidentified_record",
        "invalid_status",
    ]


def test_reject_wrong_directory(tmp_path):
    with pytest.raises(ValueError):
        reconcile(tmp_path)
    assert not list(tmp_path.iterdir())
