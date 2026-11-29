#!/usr/bin/env python3
"""Evolution adapter for BIRD: evaluate one semantic version end-to-end.

Runs ``run_evaluation.py`` as a subprocess with ``--semantic-version`` and
reduces that run's ``all_results.json`` into the adapter result contract::

    {"metrics": {...}, "cases": [...], "artifact_paths": [...]}

Stdlib-only so the evolution core can import it without BIRD dependencies.
"""

import json
import subprocess
import sys
from pathlib import Path
from tempfile import mkdtemp
from typing import Any, Dict, List, Optional

BIRD_DIR = Path(__file__).resolve().parent


class BirdEvolutionAdapter:
    """Evaluate a semantic version against a BIRD split."""

    def __init__(
        self,
        config_path: str,
        dataset: str = "minidev",
        split_dir: str = "",
        db_ids: str = "",
        output_dir: str = "",
        python: str = "",
        extra_args: Optional[List[str]] = None,
    ):
        self.config_path = str(config_path)
        self.dataset = dataset
        self.split_dir = split_dir
        self.db_ids = db_ids
        self.output_dir = output_dir or str(BIRD_DIR / "results" / "evolution")
        self.python = python or sys.executable
        self.extra_args = list(extra_args or [])

    def evaluate(
        self,
        subject: str,
        cases: Optional[List[str | int]] = None,
        output_hint: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Run the BIRD evaluation for ``subject`` and summarize it."""
        if not subject:
            raise ValueError("A semantic version is required for BIRD evolution")
        if cases is not None and not cases:
            raise ValueError("BIRD evaluation requires at least one requested case")
        managed = {
            "--config", "--dataset", "--split-dir", "--db-ids", "--question-ids",
            "--semantic-version", "--output", "--run-dir", "--resume",
        }
        for arg in self.extra_args:
            if arg.split("=", 1)[0] in managed:
                raise ValueError(f"BIRD evolution controls {arg.split('=', 1)[0]}")

        output_dir = Path(output_hint or self.output_dir).resolve()
        output_dir.mkdir(parents=True, exist_ok=True)
        run_dir = Path(mkdtemp(prefix="run-", dir=output_dir))
        cmd = [
            self.python, str(BIRD_DIR / "run_evaluation.py"),
            "--config", str(Path(self.config_path).resolve()),
            "--dataset", self.dataset,
            "--semantic-version", subject,
            "--run-dir", str(run_dir),
        ]
        if self.split_dir:
            cmd += ["--split-dir", str(Path(self.split_dir).resolve())]
        if self.db_ids:
            cmd += ["--db-ids", self.db_ids]
        if cases is not None:
            cmd += ["--question-ids", ",".join(map(str, cases))]
        cmd += self.extra_args

        completed = subprocess.run(cmd, cwd=str(BIRD_DIR), capture_output=True, text=True)
        if completed.returncode != 0:
            raise RuntimeError(
                f"BIRD evaluation failed for {subject!r} "
                f"(exit {completed.returncode}): {completed.stderr[-500:]}"
            )

        result_file = run_dir / "all_results.json"
        data = json.loads(result_file.read_text(encoding="utf-8"))
        run = data["run"]
        if run["semantic_version"] != subject:
            raise ValueError(f"BIRD evaluated {run['semantic_version']!r}, expected {subject!r}")
        results = data["results"]
        ids = {str(entry["question_id"]) for entry in results}
        if not ids or len(ids) != len(results) or ids != set(run["question_ids"]):
            raise ValueError("BIRD results do not cover the selected questions exactly once")
        if cases is not None and ids != set(map(str, cases)):
            raise ValueError("BIRD results do not match the requested cases")

        case_results = []
        for entry in results:
            if entry.get("error"):
                status = "error"
            elif entry.get("ex"):
                status = "correct"
            else:
                status = "incorrect"
            case_results.append({
                "id": entry.get("question_id"),
                "score": 1.0 if entry.get("ex") else 0.0,
                "status": status,
            })
        return {
            "metrics": data.get("metrics", {}),
            "cases": case_results,
            "artifact_paths": [str(result_file)],
        }
