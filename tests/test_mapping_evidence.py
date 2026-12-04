"""Regression tests for mapping evidence fallback in models and validation."""

from evoontology import SemanticLayer, SemanticStore, ensure_workspace
from evoontology.ontology.models import Constraint, Mapping, Relation, Term
from evoontology.validate import validate


def _sample_records(mapping):
    return {
        "terms": [{"id": "t1", "name": "revenue", "type": "metric", "definition": "Revenue"}],
        "mappings": [mapping],
        "relations": [],
        "constraints": [],
        "evidence": [{"id": "e1", "source": "schema", "query": "PRAGMA table_info(orders)"}],
    }


def test_mapping_from_dict_falls_back_to_evidence_field():
    without_validation = Mapping.from_dict(
        {"id": "m1", "term_id": "t1", "table": "orders", "evidence": ["e1"]}
    )
    with_empty_validation = Mapping.from_dict(
        {
            "id": "m2",
            "term_id": "t1",
            "table": "orders",
            "validation": {"description": "checked", "confidence": "high"},
            "evidence": ["e1"],
        }
    )
    with_source_refs = Mapping.from_dict(
        {
            "id": "m3",
            "term_id": "t1",
            "table": "orders",
            "evidence": {"source_refs": ["e1"]},
        }
    )
    prefer_validation = Mapping.from_dict(
        {
            "id": "m4",
            "term_id": "t1",
            "table": "orders",
            "validation": {"evidence": ["e_val"]},
            "evidence": ["e1"],
        }
    )
    prefer_evidence_refs = Mapping.from_dict(
        {
            "id": "m5",
            "term_id": "t1",
            "table": "orders",
            "evidence_refs": ["e_ref"],
            "validation": {"evidence": ["e_val"]},
            "evidence": ["e1"],
        }
    )

    assert without_validation.evidence_refs == ["e1"]
    assert with_empty_validation.evidence_refs == ["e1"]
    assert with_source_refs.evidence_refs == ["e1"]
    assert prefer_validation.evidence_refs == ["e_val"]
    assert prefer_evidence_refs.evidence_refs == ["e_ref"]


def test_resolve_includes_mapping_evidence_from_evidence_field(tmp_path):
    ensure_workspace(tmp_path)
    records = _sample_records(
        {
            "id": "m1",
            "term_id": "t1",
            "table": "orders",
            "column": "amount",
            "validation": {"confidence": "high"},
            "evidence": ["e1"],
        }
    )
    SemanticStore.save_version(tmp_path, "ontology_v0", records)
    SemanticStore.set_active(tmp_path, "ontology_v0")

    layer = SemanticLayer.load(str(tmp_path))
    resolved = layer.resolve(["revenue"])["results"][0]

    assert resolved["mappings"][0]["evidence_refs"] == ["e1"]
    assert [ev["id"] for ev in resolved.get("evidence", [])] == ["e1"]


def test_validate_checks_mapping_evidence_field(tmp_path):
    ensure_workspace(tmp_path)
    records = _sample_records(
        {
            "id": "m1",
            "term_id": "t1",
            "table": "orders",
            "validation": {"confidence": "high"},
            "evidence": ["e_missing"],
        }
    )
    SemanticStore.save_version(tmp_path, "ontology_v0", records)

    report = validate(str(tmp_path), version="ontology_v0")

    assert report["passed"] is False
    assert any("mapping m1: unresolved evidence ref 'e_missing'" in err for err in report["errors"])


def test_single_evidence_id_string_is_one_reference():
    # ontology-schema.md writes a single reference as a bare value.
    term = Term.from_dict({"id": "t1", "evidence": "e1"})
    relation = Relation.from_dict({"id": "r1", "source": "t1", "target": "t2", "evidence": "e1"})
    constraint = Constraint.from_dict({"id": "c1", "target": "t1", "evidence": "e1"})
    by_refs = Mapping.from_dict({"id": "m1", "term_id": "t1", "evidence_refs": "e1"})
    by_validation = Mapping.from_dict(
        {"id": "m2", "term_id": "t1", "validation": {"evidence": "e1"}}
    )
    by_evidence = Mapping.from_dict({"id": "m3", "term_id": "t1", "evidence": "e1"})

    for record in (term, relation, constraint, by_refs, by_validation, by_evidence):
        assert record.evidence_refs == ["e1"]


def test_resolve_returns_evidence_given_as_single_id_string(tmp_path):
    ensure_workspace(tmp_path)
    records = _sample_records(
        {"id": "m1", "term_id": "t1", "table": "orders", "evidence_refs": "e1"}
    )
    records["terms"][0]["evidence"] = "e1"
    records["constraints"] = [{"id": "c1", "target": "t1", "evidence": "e1"}]
    SemanticStore.save_version(tmp_path, "ontology_v0", records)
    SemanticStore.set_active(tmp_path, "ontology_v0")

    resolved = SemanticLayer.load(str(tmp_path)).resolve(["revenue"])["results"][0]

    assert resolved["term"]["evidence_refs"] == ["e1"]
    assert resolved["mappings"][0]["evidence_refs"] == ["e1"]
    assert resolved["constraints"][0]["evidence_refs"] == ["e1"]
    assert [ev["id"] for ev in resolved["evidence"]] == ["e1"]


def test_validate_checks_evidence_given_as_single_id_string(tmp_path):
    ensure_workspace(tmp_path)
    records = _sample_records(
        {"id": "m1", "term_id": "t1", "table": "orders", "evidence_refs": "e_missing"}
    )
    records["terms"][0]["evidence"] = "e_missing"
    records["constraints"] = [{"id": "c1", "target": "t1", "evidence": "e_missing"}]
    SemanticStore.save_version(tmp_path, "ontology_v0", records)

    report = validate(str(tmp_path), version="ontology_v0")

    assert report["passed"] is False
    for label in ("term t1", "mapping m1", "constraint c1"):
        assert f"{label}: unresolved evidence ref 'e_missing'" in report["errors"]
