import json

from evoontology.workflow import ProjectWorkflow
from scripts.workload_coverage import coverage


def test_scoped_coverage_counts_completed_questions_once(tmp_path):
    flow = ProjectWorkflow(tmp_path)
    project = {
        "schema_version": 1,
        "mode": "rolling_trajectory",
        "data_source": "one",
        "workload_source": {"type": "project_workload"},
        "evaluation": {"type": "llm_judge"},
        "boundary": {"strategy": "rolling_trajectory"},
    }
    flow.configure(project)
    flow.prepare(
        questions=[
            {"id": "a", "question": "private a", "topics": ["t", "t", "u"]},
            {"id": "b", "question": "private b", "topics": ["t"]},
            {"id": "c", "question": "private c"},
        ]
    )
    folder = tmp_path / "trajectories"
    folder.mkdir(exist_ok=True)
    for index, (key, status, source, version, split) in enumerate(
        [
            ("a", "failed", "one", "v1", "construction"),
            ("a", "completed", "one", "v1", "construction"),
            ("a", "completed", "one", "v1", "construction"),
            ("b", "interrupted", "one", "v1", "construction"),
            ("b", "completed", "one", "v1", "heldout"),
            ("b", "completed", "two", "v1", "construction"),
            ("c", "completed", "one", "v2", "construction"),
            ("c", "completed", "one", "v1", "test"),
        ]
    ):
        (folder / f"{index}.json").write_text(
            json.dumps(
                dict(
                    question_id=key,
                    task_status=status,
                    data_source=source,
                    ontology_version=version,
                    split=split,
                )
            )
        )
    report = coverage(tmp_path, "v1")
    assert report["total"] == {
        "questions": 3,
        "completed": 1,
        "attempted_only": 1,
        "no_trajectory": 1,
    }
    assert report["topics"]["t"] == dict(report["total"], questions=2, no_trajectory=0)
    assert report["topics"]["u"]["completed"] == 1
    assert "private" not in json.dumps(report)

    project.update(mode="fixed_split", boundary={"construction_question_ids": ["b"]})
    flow.configure(project, replace=True)
    assert coverage(tmp_path, "v1")["total"] == {
        "questions": 1,
        "completed": 0,
        "attempted_only": 1,
        "no_trajectory": 0,
    }


def test_no_workload(tmp_path):
    flow = ProjectWorkflow(tmp_path)
    flow.configure(
        {
            "schema_version": 1,
            "mode": "rolling_trajectory",
            "data_source": "one",
            "workload_source": {"type": "project_workload"},
            "evaluation": {"type": "llm_judge"},
            "boundary": {"strategy": "rolling_trajectory"},
        }
    )
    assert coverage(tmp_path, "v0")["total"]["questions"] == 0
