"""Summarize recorded tool use without printing task text or results.

    python -m scripts.trajectory_usage .evoontology [--after TASK_ID]

Counts describe stored observations, not whether an answer was correct. A
truncated result still counts as a call. The checkpoint is exclusive.
"""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from evoontology import TrajectoryStore


def summarize(records):
    """Group workflow and benchmark trajectories by version and split."""
    groups = defaultdict(Counter)
    for row in records:
        key = (row.get("ontology_version") or "(unknown)", row.get("split") or "(unknown)")
        counts = groups[key]
        if "semantic_calls" in row or "native_tool_calls" in row:
            semantic = row.get("semantic_calls", [])
            native = row.get("native_tool_calls", [])
        else:
            calls = row.get("tool_calls", [])
            semantic = [c for c in calls if c.get("category") == "semantic"]
            native = [c for c in calls if c.get("category") == "native"]
        counts["tasks"] += 1
        counts["completed"] += row.get("task_status", row.get("status")) == "completed"
        counts["with_semantic_calls"] += bool(semantic)
        counts["with_native_calls"] += bool(native)
        counts["semantic_calls"] += len(semantic)
        counts["native_calls"] += len(native)
        counts["truncated_native_results"] += sum(bool(c.get("result_truncated")) for c in native)
    return [{"version": v, "split": s, **groups[(v, s)]} for v, s in sorted(groups)]


def report(workspace, after=None):
    if not (Path(workspace) / "trajectories").is_dir():
        raise FileNotFoundError("Use an existing workspace with trajectories")
    store = TrajectoryStore(workspace)
    if after is not None:
        # list_since falls back to the full history for a missing checkpoint.
        store.load(after)
    return summarize(store.list_since(after))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace")
    parser.add_argument("--after", help="Exclude tasks at or before this saved task")
    args = parser.parse_args()
    print(json.dumps(report(args.workspace, args.after), ensure_ascii=False))


if __name__ == "__main__":
    main()
