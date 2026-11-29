"""BIRD batch selection and Resume use the same planned workload."""

import asyncio
import json
import sys

import pytest

from benchmarks.bird import run_evaluation
from benchmarks.bird.agent.models import EvalResult


@pytest.fixture
def batch(tmp_path, monkeypatch):
    config = tmp_path / "config.yaml"
    config.write_text("condition: baseline", encoding="utf-8")
    split = tmp_path / "test"
    split.mkdir()
    (split / "db.json").write_text(json.dumps({
        "db_id": "db",
        "questions": [{"question_id": qid, "question": f"Question {qid}"} for qid in (0, 1)],
    }), encoding="utf-8")
    gold = tmp_path / "gold.json"
    gold.write_text(json.dumps([{"question_id": 0, "SQL": "SELECT 1"}]), encoding="utf-8")
    monkeypatch.setattr(run_evaluation, "get_dataset_config", lambda _: {
        "split_dir": split, "questions": gold,
    })

    async def evaluate(question, config, db_id, *args, **kwargs):
        return EvalResult(
            question_id=question["question_id"], question=question["question"],
            db_id=db_id, difficulty="unknown", condition=config.condition,
            pred_sql="SELECT 1", gold_sql="SELECT 1", ex=True, turns=1,
        ), None

    def worker(job_path, result_path, *args):
        job = json.loads(job_path.read_text(encoding="utf-8"))
        from benchmarks.bird.config import ExperimentConfig
        config = ExperimentConfig.from_yaml(job["config_path"])
        result, _ = asyncio.run(evaluate(job["question"], config, job["db_id"]))
        result_path.parent.mkdir(parents=True, exist_ok=True)
        result_path.write_text(json.dumps({"entry": run_evaluation._make_entry(result)}))

    monkeypatch.setattr(run_evaluation, "run_single_question", evaluate)
    monkeypatch.setattr(run_evaluation, "_run_worker_subprocess", worker)

    def run(*args):
        monkeypatch.setattr(sys, "argv", ["run_evaluation.py", "--config", str(config), *args])
        asyncio.run(run_evaluation.main())

    return run


@pytest.mark.parametrize("parallel", ["1", "2"])
def test_question_id_zero_is_selected_in_both_modes(batch, tmp_path, parallel):
    run_dir = tmp_path / "run"
    batch("--run-dir", str(run_dir), "--parallel", parallel, "--question-ids", "0")
    result = json.loads((run_dir / "all_results.json").read_text(encoding="utf-8"))
    assert result["run"]["question_ids"] == ["0"]
    assert [entry["question_id"] for entry in result["results"]] == [0]
    assert result["metrics"]["overall_ex"] == 1.0


def test_resume_limit_keeps_original_selection(batch, tmp_path):
    run_dir = tmp_path / "run"
    batch("--run-dir", str(run_dir), "--parallel", "1", "--limit", "1")
    batch("--resume", str(run_dir), "--parallel", "2", "--limit", "1")
    result = json.loads((run_dir / "all_results.json").read_text(encoding="utf-8"))
    assert [entry["question_id"] for entry in result["results"]] == [0]
    with pytest.raises(SystemExit) as exc:
        batch("--resume", str(run_dir), "--limit", "2")
    assert exc.value.code == 2


def test_missing_question_exits_without_results(batch, tmp_path):
    run_dir = tmp_path / "run"
    with pytest.raises(SystemExit) as exc:
        batch("--run-dir", str(run_dir), "--question-ids", "99")
    assert exc.value.code == 2
    assert not run_dir.exists()
