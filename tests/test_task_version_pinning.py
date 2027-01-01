"""A running task must keep its original semantics across publication and resume."""

import json
import sqlite3

import pytest

from evoontology.ontology.store import SemanticStore
from evoontology.trajectory.trajectory import TrajectoryStore
from evoontology.workflow import ProjectWorkflow


def publish(root, version, definition):
    SemanticStore.save_version(
        root,
        version,
        {
            "terms": [{"id": "t1", "name": "revenue", "definition": definition}],
            "mappings": [],
            "relations": [],
            "constraints": [],
            "evidence": [],
        },
    )
    SemanticStore.set_active(root, version)


def test_resumed_tasks_resolve_and_archive_their_own_versions(tmp_path):
    db = tmp_path / "sales.sqlite"
    with sqlite3.connect(db) as connection:
        connection.execute("create table sales (gross integer, net integer)")
        connection.execute("insert into sales values (10, 8)")
    root = tmp_path / ".evoontology"
    flow = ProjectWorkflow(root)
    flow.configure(
        {
            "schema_version": 1,
            "mode": "rolling_trajectory",
            "data_source": str(db),
            "workload_source": {"type": "project_workload"},
            "evaluation": {"type": "llm_judge"},
            "boundary": {"strategy": "rolling_trajectory"},
        }
    )
    publish(root, "v0", "Gross receipts")
    flow.prepare(questions=[{"id": "q1", "question": "Total revenue?"}])
    old = flow.start_task("q1")["task_id"]
    publish(root, "v1", "Net receipts")
    new = flow.start_task("q1")["task_id"]

    # Finish the newer run first, reopening the project for each run.
    for task, version, expected, excluded, column, amount in [
        (new, "v1", "Net receipts", "Gross receipts", "net", 8),
        (old, "v0", "Gross receipts", "Net receipts", "gross", 10),
    ]:
        resumed = ProjectWorkflow(root)
        semantic = resumed.resolve_task(task, ["revenue"])
        assert expected in json.dumps(semantic)
        assert excluded not in json.dumps(semantic)
        observed = resumed.execute_query(task, f"select sum({column}) from sales", "total")
        assert observed["result"]["rows"] == [[amount]]
        resumed.finish_task(task, str(amount))
        with pytest.raises(ValueError, match="running task"):
            resumed.resolve_task(task, ["revenue"])
        archived = TrajectoryStore(root).load(task)
        assert archived["ontology_version"] == version
        assert archived["final_answer"] == str(amount)
        assert expected in json.dumps(archived["semantic_calls"])
        assert SemanticStore.active_version(root) == "v1"
