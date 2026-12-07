"""Benchmark runs sharing one workspace must not overwrite each other's trajectories."""

import asyncio
import json
import sys
import types
from datetime import datetime
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from evoontology import TrajectoryStore  # noqa: E402


class _DummyProvider:
    def get_provider_name(self) -> str:
        return "openai"


def test_ddr_sessions_started_in_the_same_second_get_distinct_ids(monkeypatch):
    pytest.importorskip("rich")
    pytest.importorskip("mcp")
    monkeypatch.syspath_prepend(str(REPO_ROOT / "benchmarks" / "ddr_10k"))
    from benchmarks.ddr_10k.agent import data_agent

    frozen = datetime(2026, 1, 2, 3, 4, 5)

    class _FrozenDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return frozen

    # Parallel DDR workers start their sessions at the same wall-clock second.
    monkeypatch.setattr(data_agent, "datetime", _FrozenDatetime)
    monkeypatch.setattr(data_agent, "print_session_start", lambda *args, **kwargs: None)

    ids = []
    for task in ("Analyze company A.", "Analyze company B."):
        agent = data_agent.AutonomousDataAgent(llm_provider=_DummyProvider(), mcp_configs=[])
        session = asyncio.run(agent.start_autonomous_session(task))
        ids.append(session.session_id)

    # The session id is the trajectory task id, so equal ids mean one
    # company's trajectory replaces the other's.
    assert ids[0] != ids[1]


def _insightbench_runner(monkeypatch):
    pytest.importorskip("numpy")
    pytest.importorskip("tqdm")
    monkeypatch.syspath_prepend(str(REPO_ROOT / "benchmarks" / "insightbench"))

    class _FakeAgent:
        def __init__(self, **kwargs):
            self.version = kwargs["semantic_version"]

        def get_insights(self, **kwargs):
            return [f"insight from {self.version}"], f"summary from {self.version}"

        def get_semantic_trace(self):
            return {"semantic_version": self.version, "semantic_events": []}

    fake_agents = types.ModuleType("insightbench.agents")
    fake_agents.Agent = _FakeAgent
    fake_benchmarks = types.ModuleType("insightbench.benchmarks")
    fake_benchmarks.load_dataset_dict = lambda path: json.loads(Path(path).read_text())
    fake_benchmarks.evaluate_insights = lambda **kwargs: 0.5
    fake_benchmarks.evaluate_summary = lambda **kwargs: 0.5
    monkeypatch.setitem(sys.modules, "insightbench.agents", fake_agents)
    monkeypatch.setitem(sys.modules, "insightbench.benchmarks", fake_benchmarks)
    monkeypatch.delitem(sys.modules, "insightbench.runner", raising=False)
    from insightbench import runner

    return runner


def test_insightbench_parent_and_candidate_trajectories_are_both_kept(tmp_path, monkeypatch):
    runner = _insightbench_runner(monkeypatch)
    datadir = tmp_path / "data"
    datadir.mkdir()
    (datadir / "flag-1.json").write_text(json.dumps({
        "metadata": {"goal": "Find churn drivers."},
        "insights": ["gt"],
        "summary": "gt",
    }))
    store = tmp_path / ".evoontology"

    for version in ("ontology_v0", "candidate_r1"):
        batch = runner.BatchRunner(
            agent_config={
                "semantic_enabled": True,
                "semantic_store_path": str(store),
                "semantic_version": version,
                "record_trajectories": True,
                "split": "train",
            },
            datadir=str(datadir),
            score_name="rouge1",
            output_dir=str(tmp_path / "results" / version),
        )
        assert batch.run_single_flag(1).success

    trajectories = TrajectoryStore(store).list_since()
    by_version = {t["ontology_version"]: t for t in trajectories}
    assert set(by_version) == {"ontology_v0", "candidate_r1"}
    assert by_version["ontology_v0"]["final_answer"]["insights"] == ["insight from ontology_v0"]
    assert by_version["candidate_r1"]["final_answer"]["insights"] == ["insight from candidate_r1"]
