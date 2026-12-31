"""Check task and trajectory pairs in a quiescent ProjectWorkflow workspace.

Pass a .evoontology directory. The command is read-only. Exit 1 means a
pair needs inspection. Standalone benchmark trajectories are out of scope.
"""

import argparse
import json
from pathlib import Path


def _read(path):
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict) or value.get("task_id") != path.stem:
        raise ValueError("Task ID does not match its file")
    return value


def reconcile(workspace):
    tasks = workspace / "tasks"
    if not tasks.is_dir():
        raise ValueError("Expected a workspace with a tasks directory")
    matched = running = 0
    findings = []
    for path in sorted(tasks.glob("*.json")):
        trace = workspace / "trajectories" / path.name
        try:
            task = _read(path)
            status = task.get("task_status")
            if status == "running":
                if not trace.exists():
                    running += 1
                    continue
                issue = "running_with_trajectory"
            elif status not in ("completed", "failed", "interrupted"):
                issue = "invalid_status"
            elif not trace.exists():
                issue = "missing_trajectory"
            else:
                # ProjectWorkflow.finish_task writes the same record twice.
                # Compare canonical JSON so a boolean cannot match a number.
                if json.dumps(task, sort_keys=True) == json.dumps(_read(trace), sort_keys=True):
                    matched += 1
                    continue
                issue = "different_records"
        except (ValueError, OSError):
            issue = "unreadable_or_misidentified_record"
        findings.append({"task_id": path.stem, "issue": issue})
    return {"matched": matched, "running": running, "findings": findings}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", type=Path)
    args = parser.parse_args()
    try:
        report = reconcile(args.workspace)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(report))
    return int(bool(report["findings"]))


if __name__ == "__main__":
    raise SystemExit(main())
