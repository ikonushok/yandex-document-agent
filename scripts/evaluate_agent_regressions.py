"""Сравнивает сохранённые ответы агента с эталонными статусами и страницами."""

from __future__ import annotations

import json
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
GROUND_TRUTH = PROJECT_ROOT / "data" / "ground_truth" / "agent_regression_cases.json"
ACTUAL_RESULTS = PROJECT_ROOT / "evaluation" / "agent_regression_results.json"


def main() -> None:
    expected_cases = {
        item["id"]: item
        for item in json.loads(GROUND_TRUTH.read_text(encoding="utf-8"))["cases"]
    }
    actual_cases = json.loads(ACTUAL_RESULTS.read_text(encoding="utf-8"))["cases"]
    errors: list[str] = []

    if set(actual_cases) != set(expected_cases):
        errors.append("Набор фактических сценариев не совпадает с эталоном.")

    for case_id, expected in expected_cases.items():
        actual = actual_cases.get(case_id, {})
        for field_name, status in expected["expected_statuses"].items():
            if actual.get(field_name, {}).get("status") != status:
                errors.append(f"{case_id}: неверный status для {field_name}")
        for field_name, pages in expected["expected_pages"].items():
            actual_pages = actual.get(field_name, {}).get("source", {}).get("pages")
            if actual_pages != pages:
                errors.append(f"{case_id}: неверные pages для {field_name}")
        values = [
            field.get("value") or ""
            for field in actual.values()
            if isinstance(field, dict)
        ]
        extracted_text = "\n".join(values).casefold()
        for forbidden in expected.get("forbidden_values", []):
            if forbidden.casefold() in extracted_text:
                errors.append(f"{case_id}: найдено запрещённое значение {forbidden!r}")

    if errors:
        for error in errors:
            print(f"FAIL: {error}")
        raise SystemExit(1)
    print(f"PASS: {len(expected_cases)} agent regression cases")


if __name__ == "__main__":
    main()
