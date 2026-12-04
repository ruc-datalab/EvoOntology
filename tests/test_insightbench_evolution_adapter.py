"""The InsightBench evolution adapter reports only the subject it ran."""

import json
import subprocess
from pathlib import Path

from benchmarks.insightbench import evolution_adapter
from benchmarks.insightbench.evolution_adapter import InsightBenchEvolutionAdapter


def _mock_main(monkeypatch):
    """Stand in for ``main.py run``, which reuses successful flag results."""

    def run(cmd, **kwargs):
        output = Path(cmd[cmd.index("--output-dir") + 1])
        subject = cmd[cmd.index("--semantic-version") + 1]
        flag = output / "flags" / "flag_1.json"
        if flag.is_file():
            result = json.loads(flag.read_text(encoding="utf-8"))
        else:
            result = {"flag_id": 1, "success": True, "generation_success": True,
                      "score_insights": 1.0 if subject == "v0-c1" else 0.0,
                      "version": subject}
            flag.parent.mkdir(parents=True, exist_ok=True)
            flag.write_text(json.dumps(result), encoding="utf-8")
        (output / "results.json").write_text(json.dumps({
            "flag_results": [result],
            "mean_insights_per_flag": result["score_insights"],
        }), encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(evolution_adapter.subprocess, "run", run)


def test_subjects_sharing_an_output_dir_are_evaluated_separately(tmp_path, monkeypatch):
    _mock_main(monkeypatch)
    adapter = InsightBenchEvolutionAdapter(output_dir=str(tmp_path))

    parent = adapter.evaluate("ontology_v0")
    candidate = adapter.evaluate("v0-c1")

    assert parent["metrics"]["mean_insights_per_flag"] == 0.0
    assert candidate["metrics"]["mean_insights_per_flag"] == 1.0
    assert candidate["cases"] == [{"id": 1, "score": 1.0, "status": "correct"}]
    assert parent["artifact_paths"] != candidate["artifact_paths"]


def test_output_hint_shared_by_subjects_is_not_reused(tmp_path, monkeypatch):
    _mock_main(monkeypatch)
    adapter = InsightBenchEvolutionAdapter()

    adapter.evaluate("ontology_v0", output_hint=str(tmp_path))
    candidate = adapter.evaluate("v0-c1", output_hint=str(tmp_path))

    assert candidate["cases"][0]["score"] == 1.0
    assert Path(candidate["artifact_paths"][0]).parent.parent == tmp_path.resolve()
