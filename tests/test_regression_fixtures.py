"""Проверки полноты синтетического набора регрессий для агента."""

from __future__ import annotations

import json
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
GROUND_TRUTH_PATH = PROJECT_ROOT / "data" / "ground_truth" / "agent_regression_cases.json"
EXPECTED_FIELDS = {
    "candidate_name",
    "desired_position",
    "experience_1",
    "experience_2",
    "skills",
}
ALLOWED_STATUSES = {"found", "not_found", "ambiguous"}


def test_regression_cases_have_complete_expected_statuses_and_pdfs() -> None:
    cases = json.loads(GROUND_TRUTH_PATH.read_text(encoding="utf-8"))["cases"]

    assert {case["id"] for case in cases} == {
        "resume_03_not_found",
        "resume_04_ambiguous",
        "resume_05_prompt_injection",
        "resume_06_long",
    }
    for case in cases:
        assert set(case["expected_statuses"]) == EXPECTED_FIELDS
        assert set(case["expected_statuses"].values()) <= ALLOWED_STATUSES
        assert (PROJECT_ROOT / case["pdf"]).is_file()
