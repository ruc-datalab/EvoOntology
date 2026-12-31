"""Find direct mapping dependencies before reviewing or retiring an evidence record.

Run python -m scripts.evidence_dependents .evoontology ontology_v0 e1 e2
on a validated snapshot. Uses list-valued reference fields. An alternative
reference is not a judgment that the remaining support is sufficient.
"""

import argparse
import json
from pathlib import Path

from evoontology.ontology.models import Mapping
from evoontology.ontology.store import SemanticStore


def _ids(rows):
    ids = [row["id"] for row in rows]
    if any(not isinstance(key, str) or not key.strip() for key in ids) or len(ids) != len(set(ids)):
        raise ValueError("Expected distinct non-empty string IDs within each family")
    return set(ids)


def _mapping(row):
    # Fail visibly on ambiguous reference shapes instead of iterating a string.
    validation = row.get("validation")
    evidence = row.get("evidence")
    fields = [
        row.get("evidence_refs"),
        validation.get("evidence") if isinstance(validation, dict) else None,
        evidence.get("source_refs") if isinstance(evidence, dict) else evidence,
    ]
    for refs in fields:
        if refs is not None and not isinstance(refs, list):
            raise ValueError("Expected lists of evidence IDs")
    return Mapping.from_dict(row)


def dependents(workspace, version, evidence_ids):
    selected, records = SemanticStore.load_records(workspace, version)
    known = _ids(records["evidence"])
    _ids(records["mappings"])
    targets = set(evidence_ids)
    if not targets or not targets <= known:
        raise ValueError("Supply one or more known evidence IDs")
    affected = []
    for row in sorted(records["mappings"], key=lambda r: r["id"]):
        mapping = _mapping(row)
        refs = set(mapping.evidence_refs)
        if refs & targets:
            affected.append(
                {
                    "mapping_id": mapping.id,
                    "term_id": mapping.term_id,
                    "reviewed_refs": sorted(refs & targets),
                    "remaining_known_refs": sorted((refs & known) - targets),
                }
            )
    return {"version": selected, "mappings": affected}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", type=Path)
    parser.add_argument("version")
    parser.add_argument("evidence_ids", nargs="+")
    args = parser.parse_args()
    try:
        report = dependents(args.workspace, args.version, args.evidence_ids)
    except (KeyError, ValueError, OSError, TypeError) as exc:
        parser.error(str(exc))
    print(json.dumps(report))


if __name__ == "__main__":
    main()
