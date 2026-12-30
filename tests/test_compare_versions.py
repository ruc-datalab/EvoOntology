import json

import pytest

from evoontology import SemanticStore
from scripts.compare_versions import compare_versions


def test_reports_structural_changes_without_switching_active_version(tmp_path):
    base = {
        "terms": [{"id": "t", "definition": "private", "optional": None}, {"id": "z"}],
        "evidence": [{"id": "t", "details": {"a": 1, "b": 2}}],
    }
    candidate = {
        "terms": [{"id": "a"}, {"id": "t", "definition": "changed", "count": 1}],
        "evidence": [{"id": "t", "details": {"b": 2, "a": 1}}],
    }
    SemanticStore.save_version(tmp_path, "ontology_v0", base)
    SemanticStore.set_active(tmp_path, "ontology_v0")
    SemanticStore.save_version(tmp_path, "v0-c1", candidate)
    result = compare_versions(tmp_path, "ontology_v0", "v0-c1")
    assert result["changes"]["terms"] == {
        "added": ["a"],
        "removed": ["z"],
        "modified": {"t": ["count", "definition", "optional"]},
    }
    assert not result["changes"]["evidence"]["modified"]
    assert "private" not in json.dumps(result)
    assert SemanticStore.active_version(tmp_path) == "ontology_v0"


def test_reordering_records_is_not_an_edit_but_boolean_is_not_a_number(tmp_path):
    SemanticStore.save_version(tmp_path, "a", {"terms": [{"id": "a"}, {"id": "b", "x": True}]})
    SemanticStore.save_version(tmp_path, "b", {"terms": [{"id": "b", "x": 1}, {"id": "a"}]})
    assert compare_versions(tmp_path, "a", "b")["changes"]["terms"]["modified"] == {"b": ["x"]}


@pytest.mark.parametrize("records", [[{}], [{"id": " "}], [{"id": "x"}, {"id": "x"}]])
def test_rejects_ambiguous_records(tmp_path, records):
    SemanticStore.save_version(tmp_path, "a", {"terms": records})
    with pytest.raises(ValueError):
        compare_versions(tmp_path, "a", "a")
