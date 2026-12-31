"""Audit paired A/B judgments without changing the evaluation gate.

Run python -m scripts.audit_judge_order reviews.json where the file is a list:
[{"case_id":"q1","parent_first":{"winner":"A"},"candidate_first":{"winner":"B"}}]
Use the same two answers and rubric for both presentations. A disagreement
is a review signal, not proof of a position effect.
"""

import argparse
import json
from pathlib import Path

from evoontology import EvaluationGate


def _decode(review, swap):
    if not isinstance(review, dict) or review.get("winner") not in ("A", "B", "tie"):
        raise ValueError("Both orders need an A, B or tie judgment")
    flag = review.get("critical_error")
    if flag is not None and not isinstance(flag, bool) and flag not in ("A", "B"):
        raise ValueError("Invalid critical_error")
    mapping = EvaluationGate.anonymize(None, None, swap=swap)
    return EvaluationGate.decode(review, mapping)


def audit(pairs):
    """Compare decoded winners and candidate critical errors separately."""
    if not isinstance(pairs, list) or not pairs:
        raise ValueError("Expected a non-empty list of judgment pairs")
    seen = set()
    winner_changes = []
    error_changes = []
    for pair in pairs:
        case = pair.get("case_id") if isinstance(pair, dict) else None
        if not isinstance(case, str) or not case.strip() or case in seen:
            raise ValueError("Expected distinct nonblank case IDs")
        seen.add(case)
        first = _decode(pair.get("parent_first"), False)
        second = _decode(pair.get("candidate_first"), True)
        if first["winner"] != second["winner"]:
            winner_changes.append(case)
        if first["critical_error"] != second["critical_error"]:
            error_changes.append(case)
    return {
        "pairs": len(seen),
        "winner_changes": winner_changes,
        "candidate_error_changes": error_changes,
        "stable_pairs": len(seen.difference(winner_changes, error_changes)),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reviews", type=Path)
    args = parser.parse_args()
    try:
        report = audit(json.loads(args.reviews.read_text(encoding="utf-8")))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(report))


if __name__ == "__main__":
    main()
