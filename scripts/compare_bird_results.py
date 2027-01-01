"""Compare two BIRD all_results.json files on the same question panel.

Run python -m scripts.compare_bird_results baseline.json candidate.json.
Use the same dataset revision and grading settings for both runs.
"""

import argparse
import json
from pathlib import Path


def _index(run):
    if not isinstance(run, dict) or not isinstance(run.get("results"), list) or not run["results"]:
        raise ValueError("Expected a nonempty results array")
    index = {}
    for row in run["results"]:
        if not isinstance(row, dict):
            raise ValueError("Expected BIRD result objects")
        db = row.get("db_id")
        qid = row.get("question_id")
        if (
            not isinstance(db, str)
            or not db.strip()
            or type(qid) not in (str, int)
            or not str(qid).strip()
        ):
            raise ValueError("Invalid database or question ID")
        key = (db, str(qid))
        if key in index:
            raise ValueError("Duplicate database and question ID")
        if not isinstance(row.get("ex"), bool):
            raise ValueError("Expected boolean ex")
        index[key] = row
    return index


def compare(baseline, candidate):
    left, right = _index(baseline), _index(candidate)
    if left.keys() != right.keys():
        raise ValueError("Runs must contain the same database and question IDs")
    by_db = {}
    for key in sorted(left):
        db, _ = key
        a, b = left[key], right[key]
        if any(a.get(field) != b.get(field) for field in ("difficulty", "question", "gold_sql")):
            raise ValueError("Question metadata differs between runs")
        counts = by_db.setdefault(
            db, {"gained": 0, "lost": 0, "both_correct": 0, "both_wrong": 0, "new_errors": 0}
        )
        if a["ex"] == b["ex"]:
            counts["both_correct" if a["ex"] else "both_wrong"] += 1
        else:
            counts["gained" if b["ex"] else "lost"] += 1
        if b.get("error") and not a.get("error"):
            counts["new_errors"] += 1
    return by_db


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    try:
        report = compare(
            *(json.loads(p.read_text(encoding="utf-8")) for p in (args.baseline, args.candidate))
        )
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
