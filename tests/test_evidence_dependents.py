import json

import pytest

from evoontology.ontology.store import SemanticStore
from scripts.evidence_dependents import dependents


def save(root, rows):
    records = {
        "terms": [],
        "mappings": rows,
        "relations": [],
        "constraints": [],
        "evidence": [{"id": key, "query": "sensitive"} for key in ["one", "two", "three"]],
    }
    SemanticStore.save_version(root, "v1", records)


def test_joint_review_and_known_alternatives(tmp_path):
    save(
        tmp_path,
        [
            {
                "id": "z",
                "term_id": "t",
                "validation": {"evidence": ["one", "two", "two", "missing"]},
            },
            {"id": "a", "target_term": "b", "evidence": {"source_refs": ["one", "three"]}},
            {"id": "skip", "evidence_refs": ["three"], "evidence": ["one"]},
        ],
    )
    report = dependents(tmp_path, "v1", ["two", "one"])
    assert report == {
        "version": "v1",
        "mappings": [
            {
                "mapping_id": "a",
                "term_id": "b",
                "reviewed_refs": ["one"],
                "remaining_known_refs": ["three"],
            },
            {
                "mapping_id": "z",
                "term_id": "t",
                "reviewed_refs": ["one", "two"],
                "remaining_known_refs": [],
            },
        ],
    }
    assert "sensitive" not in json.dumps(report)
    assert not (tmp_path / "active.json").exists()


def test_unused_and_unknown_evidence_are_distinct(tmp_path):
    save(tmp_path, [])
    assert dependents(tmp_path, "v1", ["one"])["mappings"] == []
    with pytest.raises(ValueError, match="known"):
        dependents(tmp_path, "v1", ["no"])


@pytest.mark.parametrize(
    "rows",
    [
        [{"id": "a"}, {"id": "a"}],
        [{"id": "a", "evidence_refs": "one"}],
        [{"id": "a", "validation": {"evidence": "one"}}],
    ],
)
def test_ambiguous_references_or_ids_fail(tmp_path, rows):
    save(tmp_path, rows)
    with pytest.raises(ValueError):
        dependents(tmp_path, "v1", ["one"])
