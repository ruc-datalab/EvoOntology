"""The DDR-10K evolution adapter judges only the logs of the subject it ran."""

import json
import subprocess
from pathlib import Path

from benchmarks.ddr_10k import evolution_adapter
from benchmarks.ddr_10k.evolution_adapter import DDREvolutionAdapter


def _mock_ddr(monkeypatch):
    """Stand in for run_agent.py (skips entities with logs) and run_evaluation.py."""

    def run(cmd, **kwargs):
        log_dir = Path(cmd[cmd.index("--log-dir") + 1])
        entity_log = log_dir / "company_1" / "version.txt"
        if cmd[1].endswith("run_agent.py"):
            if not entity_log.parent.exists():
                entity_log.parent.mkdir(parents=True)
                entity_log.write_text(cmd[cmd.index("--semantic-version") + 1], encoding="utf-8")
        else:
            version = entity_log.read_text(encoding="utf-8")
            score = 100.0 if version == "v0-c1" else 0.0
            Path(cmd[cmd.index("--output") + 1]).write_text(json.dumps({
                "overall_statistics": {"judged_version": version},
                "entity_results": [{
                    "entity_id": "company_1",
                    "summary": {"message_wise_context": {"correct_percentage": score}},
                }],
            }), encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(evolution_adapter.subprocess, "run", run)


def test_subjects_sharing_a_log_dir_are_generated_separately(tmp_path, monkeypatch):
    _mock_ddr(monkeypatch)
    adapter = DDREvolutionAdapter("10k", log_dir=str(tmp_path / "logs"))

    parent = adapter.evaluate("ontology_v0", output_hint=str(tmp_path / "parent"))
    candidate = adapter.evaluate("v0-c1", output_hint=str(tmp_path / "candidate"))

    assert parent["metrics"] == {"judged_version": "ontology_v0"}
    assert candidate["metrics"] == {"judged_version": "v0-c1"}
    assert candidate["cases"] == [{"id": "company_1", "score": 1.0, "status": "correct"}]


def test_output_hint_shared_by_subjects_is_not_reused(tmp_path, monkeypatch):
    _mock_ddr(monkeypatch)
    adapter = DDREvolutionAdapter("10k")

    adapter.evaluate("ontology_v0", output_hint=str(tmp_path))
    candidate = adapter.evaluate("v0-c1", output_hint=str(tmp_path))

    assert candidate["metrics"] == {"judged_version": "v0-c1"}
    assert candidate["artifact_paths"][0].startswith(str(tmp_path.resolve()))
