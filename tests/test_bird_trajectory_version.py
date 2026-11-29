"""BIRD trajectories record the semantic version the agent actually used."""

import asyncio
import sqlite3
import sys
import types

import pytest

from benchmarks.bird.trajectory_recorder import record_trajectory
from evoontology import SemanticStore, TrajectoryStore

_EMPTY = {"terms": [], "mappings": [], "relations": [], "constraints": [], "evidence": []}


def _workspace(tmp_path):
    store = tmp_path / "store"
    SemanticStore.save_version(store, "ontology_v0", _EMPTY)
    SemanticStore.save_version(store, "candidate_r1", _EMPTY)
    SemanticStore.set_active(store, "ontology_v0")
    return store


def test_batch_trajectories_are_kept_per_version(tmp_path):
    store = _workspace(tmp_path)
    trajectories = TrajectoryStore(store)
    question = {"db_id": "db", "question": "How many?", "question_id": 7, "messages": []}
    parent = record_trajectory(str(store), **question, final_answer="parent")
    candidate = record_trajectory(
        str(store), **question, ontology_version="candidate_r1", final_answer="candidate",
    )
    assert candidate != parent
    assert record_trajectory(
        str(store), **question, ontology_version="candidate_r1", final_answer="updated",
    ) == candidate
    assert trajectories.load(parent)["ontology_version"] == "ontology_v0"
    assert trajectories.load(parent)["final_answer"] == "parent"
    assert trajectories.load(candidate)["ontology_version"] == "candidate_r1"
    assert trajectories.load(candidate)["final_answer"] == "updated"
    assert len(trajectories.list_since()) == 2

    single_args = {"db_id": "db", "question": "How many?", "messages": []}
    assert record_trajectory(str(store), **single_args) != record_trajectory(str(store), **single_args)


@pytest.mark.parametrize("explicit", [True, False])
def test_evaluation_records_the_version_used_at_start(tmp_path, monkeypatch, explicit):
    from benchmarks.bird import run_evaluation
    from benchmarks.bird.config import ExperimentConfig
    from benchmarks.bird.tceo.runtime import BIRDSemanticLayer

    store = _workspace(tmp_path)
    (store / "manifest.md").write_text("Ontology layer version: stale", encoding="utf-8")
    expected = "candidate_r1" if explicit else "ontology_v0"
    db_dir = tmp_path / "dbs"
    (db_dir / "db").mkdir(parents=True)
    conn = sqlite3.connect(db_dir / "db" / "db.sqlite")
    conn.execute("CREATE TABLE t (a)")
    conn.commit()
    conn.close()
    monkeypatch.setattr(run_evaluation, "DB_DIR", db_dir)
    fake_providers = types.ModuleType("benchmarks.bird.agent.llm_providers")
    fake_providers.create_llm_provider = lambda **kwargs: object()
    monkeypatch.setitem(sys.modules, "benchmarks.bird.agent.llm_providers", fake_providers)

    class FakeClient:
        async def connect_to_servers(self, configs):
            args = configs[0]["args"]
            assert args[args.index("--version") + 1] == expected
            assert args[args.index("--store") + 1] == str(store)
            assert BIRDSemanticLayer(str(store), version=expected).version == expected

        async def close(self):
            pass

    class FakeAgent:
        semantic_call_count = 0

        def __init__(self, **kwargs):
            pass

        async def start_session(self, **kwargs):
            self.session = types.SimpleNamespace(pred_sql="SELECT a FROM t", total_turns=1)
            return self.session

        async def run(self):
            if not explicit:
                SemanticStore.set_active(store, "candidate_r1")
                raise RuntimeError("task failed")

        def export_trace(self):
            return {"messages": []}

    config = ExperimentConfig()
    config.condition = "semantic"
    config.semantic.enabled = True
    config.semantic.store_path = str(store)
    config.semantic.version = "candidate_r1" if explicit else ""
    config.mcp_servers = [{
        "name": "semantic", "module": "tool_server.semantic_mcp",
        "args": ["--store", "other_workspace", "--version", "stale_version"],
    }]

    question = {"question_id": 7, "question": "How many?", "SQL": "SELECT a FROM t"}
    result, _ = asyncio.run(run_evaluation.run_single_question(
        question, config, "db", {}, FakeClient, FakeAgent, BIRDSemanticLayer,
        record_trajectories=True, split="train",
    ))
    record, = TrajectoryStore(store).list_since()
    assert record["ontology_version"] == expected
    assert record["task_status"] == ("completed" if explicit else "failed")
    assert result.error == ("" if explicit else "task failed")
    assert SemanticStore.active_version(store) == ("ontology_v0" if explicit else "candidate_r1")
