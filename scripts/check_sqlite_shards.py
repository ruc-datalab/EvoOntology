"""Compare SQLite table shapes before reusing ontology bindings across shards.

    python -m scripts.check_sqlite_shards reference.db shard_01.db shard_02.db

Use local, trusted snapshots. Only table and column metadata is read. The
check covers column order, declared types, nullability, key position and
hidden/generated column kinds. It does not compare data, views, expressions,
indexes, foreign keys or business meaning, or change workspace routing.
"""

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path


def table_shapes(path):
    """Use a read-only URI so misspelled filenames never create databases."""
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("BEGIN")
        tables = db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT GLOB 'sqlite_*'"
        )
        shapes = {}
        for (name,) in tables:
            columns = db.execute(
                'SELECT name, type, "notnull", pk, hidden FROM pragma_table_xinfo(?) ORDER BY cid',
                (name,),
            )
            shapes[name] = list(columns)
        if not shapes:
            raise ValueError("expected at least one user table")
        return shapes


def differences(reference, candidate):
    return {
        "missing": sorted(reference.keys() - candidate.keys()),
        "extra": sorted(candidate.keys() - reference.keys()),
        "changed": sorted(
            name
            for name in reference.keys() & candidate.keys()
            if reference[name] != candidate[name]
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("shards", type=Path, nargs="+")
    args = parser.parse_args()
    different = False
    try:
        reference = table_shapes(args.reference)
        for path in args.shards:
            diff = differences(reference, table_shapes(path))
            print(json.dumps({"shard": str(path), **diff}, ensure_ascii=False))
            different |= any(diff.values())
    except (sqlite3.Error, ValueError) as exc:
        parser.error(str(exc))
    return int(different)


if __name__ == "__main__":
    raise SystemExit(main())
