"""Print a read-only change inventory from a repository checkout.

    python -m scripts.compare_versions .evoontology ontology_v0 v0-c1

Only record identifiers and changed top-level field names are reported.
The order of records is ignored. Nested list order remains significant.
This inventory does not validate the semantics or authorize publication.
"""

import argparse
import json

from evoontology import SemanticStore


def _index(rows):
    records = {}
    for row in rows:
        key = row.get("id") if isinstance(row, dict) else None
        if not isinstance(key, str) or not key.strip() or key in records:
            raise ValueError("Each family must have unique, nonempty string IDs")
        records[key] = row
    return records


def compare_versions(workspace, parent: str, candidate: str) -> dict:
    """Compare all families without loading or changing the active version."""
    if not parent or not candidate:
        raise ValueError("Specify both versions")
    _, before = SemanticStore.load_records(workspace, version=parent)
    _, after = SemanticStore.load_records(workspace, version=candidate)
    changes = {}
    for family in sorted(before):
        left, right = _index(before[family]), _index(after[family])
        modified = {}
        for key in sorted(left.keys() & right.keys()):
            old, new = left[key], right[key]
            fields = sorted(
                name
                for name in old.keys() | new.keys()
                if name not in old
                or name not in new
                or json.dumps(old[name], sort_keys=True) != json.dumps(new[name], sort_keys=True)
            )
            if fields:
                modified[key] = fields
        changes[family] = {
            "added": sorted(right.keys() - left.keys()),
            "removed": sorted(left.keys() - right.keys()),
            "modified": modified,
        }
    return {"parent": parent, "candidate": candidate, "changes": changes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace")
    parser.add_argument("parent")
    parser.add_argument("candidate")
    args = parser.parse_args()
    print(
        json.dumps(
            compare_versions(args.workspace, args.parent, args.candidate), ensure_ascii=False
        )
    )


if __name__ == "__main__":
    main()
