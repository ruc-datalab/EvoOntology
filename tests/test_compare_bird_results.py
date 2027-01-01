import json

import pytest

from scripts.compare_bird_results import compare


def row(qid, ex, db="books", **extra):
    return dict(question_id=qid, db_id=db, ex=ex, question="private", gold_sql="private", **extra)


def test_equal_totals_can_hide_a_regression():
    before = [row(0, True), row(1, False), row(0, True, "other"), row(2, False)]
    after = [row(2, False), row(1, True), row("0", False, error="sensitive"), row(0, True, "other")]
    report = compare({"results": before}, {"results": after})
    assert report["books"] == {
        "gained": 1,
        "lost": 1,
        "both_correct": 0,
        "both_wrong": 1,
        "new_errors": 1,
    }
    assert report["other"]["both_correct"] == 1
    assert "private" not in json.dumps(report)
    assert "sensitive" not in json.dumps(report)


@pytest.mark.parametrize(
    "bad",
    [
        [],
        [row("q", True)],
        [row(1, True), row("1", False)],
        [row(1, "false")],
        [row(True, True)],
        [row(1, False, difficulty="simple")],
        [row(1, True, db="other")],
        [dict(row(1, True), gold_sql="changed")],
    ],
)
def test_reject_uncomparable_panels(bad):
    with pytest.raises(ValueError):
        compare({"results": [row(1, True)]}, {"results": bad})
