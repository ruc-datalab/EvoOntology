# Run interleaved SQLite tasks in separate workspaces

A project has one configured data source. When two SQLite files have the
same schema, give each file its own workspace and load the same reviewed
ontology snapshot into each. This lets both tasks stay open at once without
replacing either project's configuration.

Run the example below from the repository root in a Python interpreter.
It creates temporary databases and workspaces, reuses the same question ID
and event ID, and completes the tasks in reverse order. All queries go
through the workflow's built-in read-only query method.

```python
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from evoontology.ontology.store import SemanticStore
from evoontology.trajectory.trajectory import TrajectoryStore
from evoontology.workflow import ProjectWorkflow

snapshot = {
    "terms": [{"id": "t1", "name": "units", "definition": "Units shipped"}],
    "mappings": [{"id": "m1", "term_id": "t1", "table": "shipments", "column": "units"}],
    "relations": [],
    "constraints": [],
    "evidence": [],
}


def start(root, shard, units):
    database = root / f"{shard}.sqlite"
    with closing(sqlite3.connect(database)) as db, db:
        db.execute("CREATE TABLE shipments (units INTEGER)")
        db.execute("INSERT INTO shipments VALUES (?)", (units,))

    workflow = ProjectWorkflow(root / shard / ".evoontology")
    workflow.configure({
        "schema_version": 1,
        "mode": "rolling_trajectory",
        "data_source": str(database),
        "workload_source": {"type": "project_workload"},
        "evaluation": {"type": "llm_judge"},
        "boundary": {"strategy": "rolling_trajectory"},
    })
    SemanticStore.save_version(workflow.root, "ontology_v0", snapshot)
    SemanticStore.set_active(workflow.root, "ontology_v0")
    workflow.prepare(questions=[{"id": "q1", "question": "How many units shipped?"}])
    task = workflow.start_task("q1")
    return workflow, task["task_id"]


with TemporaryDirectory() as tmp:
    root = Path(tmp).resolve()
    tasks = {name: start(root, name, units) for name, units in [("east", 3), ("west", 8)]}
    for name in ("west", "east"):
        workflow, task_id = tasks[name]
        query = workflow.execute_query(task_id, "SELECT SUM(units) FROM shipments", "read")
        assert query["status"] == "ok", query
        workflow.finish_task(task_id, query["result"]["rows"][0][0])

    for name, expected in [("east", 3), ("west", 8)]:
        workflow, task_id = tasks[name]
        traces = TrajectoryStore(workflow.root).list_since()
        assert len(traces) == 1
        assert traces[0]["task_id"] == task_id
        assert traces[0]["final_answer"] == expected
        assert traces[0]["data_source"] == str(root / f"{name}.sqlite")
```

## What remains separate

- Keep an external mapping from approved shard names to workspace paths.
  Use the same workspace for every operation on a task. In a persistent
  setup, check the stored source before reuse. The example initializes
  fresh workspaces and never replaces an existing configuration.
- The versions have equal starting records. Each workspace has its own
  active pointer, trajectory history, triggers and publication decisions.
  Pin and verify the same snapshot before comparing results across shards.
- For a cross-shard report, identify each run by shard and task ID. Matching
  question IDs alone cannot identify the source. This setup does not pool
  trajectories or implement routing within one shared workspace.
