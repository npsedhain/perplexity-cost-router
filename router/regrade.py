"""Re-apply the current graders to raw answers already in the runs log.

No API calls. The previous pass/fail is kept on each row as ``grade_v1``
the first time that row is regraded, and is not overwritten after that.
"""

from __future__ import annotations

import json
from pathlib import Path

from router.graders import grade
from router.tasks import Task


def regrade_file(path: Path, tasks: list[Task], gold: dict) -> str:
    if not path.exists():
        return f"No runs in {path}."
    rows: list[dict] = []
    with path.open(encoding="utf-8") as handle:
        for lineno, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{lineno}: invalid JSON") from exc
            if not isinstance(payload, dict):
                raise ValueError(f"{path}:{lineno}: row is not an object")
            rows.append(payload)
    by_id = {task.id: task for task in tasks}
    graded = 0
    flipped = 0
    skipped = 0
    for row in rows:
        task = by_id.get(row.get("task"))
        answer = row.get("raw_answer")
        if task is None or not isinstance(answer, str) or not answer.strip():
            skipped += 1
            continue
        if row.get("grade_v1") is None:
            row["grade_v1"] = {
                "passed": row.get("passed"),
                "grader": row.get("grader"),
                "grade_detail": row.get("grade_detail"),
            }
        before = row.get("passed")
        result = grade(task.grader, answer, gold[task.grader.snapshot])
        row["passed"] = result.passed
        row["grader"] = result.grader
        row["grade_detail"] = result.detail
        graded += 1
        if before is not result.passed:
            flipped += 1
    text = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    path.write_text(text, encoding="utf-8")
    return (
        f"regraded {graded} rows with a raw answer in {path}; "
        f"{flipped} changed pass/fail; {skipped} skipped (no answer or unknown task)."
    )
