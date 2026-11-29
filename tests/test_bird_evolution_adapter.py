"""The BIRD evolution adapter reports only the results of its own run."""

import json
import subprocess
from pathlib import Path

import pytest

from benchmarks.bird import evolution_adapter
from benchmarks.bird.evolution_adapter import BirdEvolutionAdapter


def _write_results(run_dir: Path, subject: str, ex: bool) -> None:
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "all_results.json").write_text(json.dumps({
        "run": {"semantic_version": subject, "question_ids": ["0"]},
        "metrics": {"overall_ex": float(ex)},
        "results": [{"question_id": 0, "ex": ex}],
    }), encoding="utf-8")


def _mock_run(monkeypatch, write):
    def run(cmd, **kwargs):
        output = Path(cmd[cmd.index("--run-dir") + 1])
        subject = cmd[cmd.index("--semantic-version") + 1]
        write(output, subject, cmd)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(evolution_adapter.subprocess, "run", run)


def test_run_without_results_does_not_use_another_subject(tmp_path, monkeypatch):
    _write_results(tmp_path / "parent_run", "ontology_v0", True)
    _mock_run(monkeypatch, lambda output, subject, cmd:
              _write_results(tmp_path / "unrelated_run", "unrelated", True))
    adapter = BirdEvolutionAdapter("config.yaml", output_dir=str(tmp_path))
    with pytest.raises(FileNotFoundError):
        adapter.evaluate("candidate_r1")


def test_subjects_share_output_root_and_reuse_question_ids(tmp_path, monkeypatch):
    def write(output, subject, cmd):
        assert cmd[cmd.index("--db-ids") + 1] == "db"
        if subject == "candidate_r1":
            assert cmd[cmd.index("--question-ids") + 1] == "0"
        _write_results(output, subject, subject == "ontology_v0")

    _mock_run(monkeypatch, write)
    adapter = BirdEvolutionAdapter("config.yaml", db_ids="db", output_dir=str(tmp_path))
    parent = adapter.evaluate("ontology_v0")
    candidate = adapter.evaluate("candidate_r1", cases=[str(parent["cases"][0]["id"])])
    assert parent["metrics"]["overall_ex"] == 1.0
    assert candidate["metrics"]["overall_ex"] == 0.0
    assert parent["artifact_paths"] != candidate["artifact_paths"]
    assert candidate["cases"] == [{"id": 0, "score": 0.0, "status": "incorrect"}]


def test_rejects_results_for_a_different_version(tmp_path, monkeypatch):
    _mock_run(monkeypatch, lambda output, subject, cmd:
              _write_results(output, "ontology_v0", True))
    adapter = BirdEvolutionAdapter("config.yaml", output_dir=str(tmp_path))
    with pytest.raises(ValueError, match="expected 'candidate_r1'"):
        adapter.evaluate("candidate_r1", cases=[0])
