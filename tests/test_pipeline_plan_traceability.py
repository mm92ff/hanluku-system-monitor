from __future__ import annotations

from pathlib import Path
import re


ROOT = Path(__file__).parents[1]
ID_PATTERN = re.compile(r"\b(?:LIN|WIN|BKP)-[A-Z]+-\d{3}\b")
MATRIX_ROW = re.compile(
    r"^\|\s*((?:LIN|WIN|BKP)-[A-Z]+-\d{3})\s*"
    r"\|\s*(AUTOMATISIERT|CI|EXTERN_OFFEN)\s*\|\s*(\S.*?)\s*\|$"
)


def test_every_pipeline_plan_id_has_exactly_one_traceability_mapping():
    plan = (ROOT / "plans" / "linux-pipeline-testplan.md").read_text(encoding="utf-8")
    matrix = (
        ROOT / "docs" / "release-tests" / "test-coverage-matrix.md"
    ).read_text(encoding="utf-8")
    plan_ids = set(ID_PATTERN.findall(plan))
    rows = [
        match.groups()
        for line in matrix.splitlines()
        if (match := MATRIX_ROW.fullmatch(line)) is not None
    ]
    mapped_ids = [test_id for test_id, _, _ in rows]

    assert plan_ids
    assert len(mapped_ids) == len(set(mapped_ids)), "Duplicate test IDs in coverage matrix"
    assert set(mapped_ids) == plan_ids
    assert all(evidence.strip() for _, _, evidence in rows)
