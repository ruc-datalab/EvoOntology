import json
import sys

import pytest

from scripts.audit_judge_order import audit, main


def pair(case, left="A", right="B", first=None, second=None):
    return {
        "case_id": case,
        "parent_first": {"winner": left, "critical_error": first, "reason": "private"},
        "candidate_first": {"winner": right, "critical_error": second},
    }


def test_swaps_are_decoded_before_comparison():
    rows = [
        pair("parent"),
        pair("candidate", "B", "A", "B", "A"),
        pair("tie", "tie", "tie"),
        pair("position", "A", "A"),
        pair("flag", "A", "B", "A", "A"),
        pair("both", "tie", "B", True, False),
    ]
    assert audit(rows) == {
        "pairs": 6,
        "winner_changes": ["position", "both"],
        "candidate_error_changes": ["flag", "both"],
        "stable_pairs": 3,
    }


@pytest.mark.parametrize(
    "rows",
    [
        [],
        {},
        [None],
        [pair("")],
        [pair("x"), pair("x")],
        [{"case_id": "x", "parent_first": {"winner": "A"}}],
        [pair("x", "invalid")],
        [pair("x", "A", "B", 1)],
        [pair("x", "B", "A", None, "both")],
    ],
)
def test_incomplete_or_ambiguous_panels_fail(rows):
    with pytest.raises(ValueError):
        audit(rows)


def test_cli_omits_judge_text(tmp_path, monkeypatch, capsys):
    source = tmp_path / "pairs.json"
    source.write_text(json.dumps([pair("one")]))
    monkeypatch.setattr(sys, "argv", ["audit", str(source)])
    main()
    output = capsys.readouterr().out
    assert "private" not in output
    assert json.loads(output)["stable_pairs"] == 1
