"""Inspect construction workload execution for the current project and one version.

Run python -m scripts.workload_coverage .evoontology ontology_v0.
This counts unique saved questions with a completed trajectory, not accuracy.
"""

import argparse
import json
from collections import defaultdict
from pathlib import Path

from evoontology.workflow import read_json, source_key
from evoontology.workspace import load_project


def coverage(root, version):
    project = load_project(root)
    source = source_key(project["data_source"])
    fixed = project["mode"] == "fixed_split"
    allowed = {str(q) for q in project["boundary"].get("construction_question_ids", [])}
    questions = read_json(root / "workload" / "questions.json", {"questions": []})["questions"]
    groups = defaultdict(set)
    selected = set()
    for row in questions:
        if source_key(row.get("data_source")) != source or row.get("purpose") != "construction":
            continue
        key = row["id"]
        if fixed and key not in allowed:
            continue
        if key in selected:
            raise ValueError("Duplicate question ID for current data source")
        selected.add(key)
        for topic in row.get("topics", []):
            groups[topic].add(key)

    attempted = set()
    finished = set()
    for path in sorted((root / "trajectories").glob("*.json")):
        record = read_json(path)
        key = record.get("question_id")
        if (
            record.get("split") != "construction"
            or key not in selected
            or record.get("ontology_version") != version
            or source_key(record.get("data_source")) != source
        ):
            continue
        attempted.add(key)
        if record.get("task_status") == "completed":
            finished.add(key)

    def counts(keys):
        return {
            "questions": len(keys),
            "completed": len(keys & finished),
            "attempted_only": len((keys & attempted) - finished),
            "no_trajectory": len(keys - attempted),
        }

    return {
        "total": counts(selected),
        "topics": {name: counts(keys) for name, keys in sorted(groups.items())},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", type=Path)
    parser.add_argument("version")
    args = parser.parse_args()
    print(json.dumps(coverage(args.workspace, args.version), ensure_ascii=False))


if __name__ == "__main__":
    main()
