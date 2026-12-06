"""Модульные тесты JSON-контракта резюме."""

from __future__ import annotations

from copy import deepcopy

import pytest

from src.schemas import (
    MAX_CANDIDATE_NAME_LENGTH,
    MAX_EXPERIENCE_LENGTH,
    FieldStatus,
    PayloadValidationError,
    TextTooLongError,
    validate_resume_payload,
)


def found(value: str, pages: list[int] | None = None) -> dict[str, object]:
    return {
        "status": "found",
        "value": value,
        "source": {"pages": pages or [1], "evidence": "Синтетический фрагмент"},
    }


def valid_payload() -> dict[str, object]:
    return {
        "candidate_name": found("Синтетическое имя"),
        "desired_position": found("Синтетическая должность"),
        "experience_1": found("Синтетический опыт 1"),
        "experience_2": found("Синтетический опыт 2", [2]),
        "skills": found("Python, SQL", [2]),
    }


def test_valid_payload_is_typed_and_preserves_source() -> None:
    payload = validate_resume_payload(valid_payload())

    assert payload.candidate_name.status is FieldStatus.FOUND
    assert payload.skills.source is not None
    assert payload.skills.source.pages == [2]


def test_pages_are_deduplicated_without_sorting() -> None:
    raw = valid_payload()
    raw["skills"] = found("Python, SQL", [3, 1, 3, 2, 1])

    payload = validate_resume_payload(raw)

    assert payload.skills.source is not None
    assert payload.skills.source.pages == [3, 1, 2]


def test_missing_required_field_returns_schema_invalid() -> None:
    raw = valid_payload()
    raw.pop("candidate_name")

    with pytest.raises(PayloadValidationError) as exc_info:
        validate_resume_payload(raw)

    assert exc_info.value.code == "schema_invalid"
    assert any(error["loc"] == ("candidate_name",) for error in exc_info.value.errors)


def test_page_number_must_be_an_integer() -> None:
    raw = valid_payload()
    raw["skills"] = found("Python, SQL", ["2"])  # type: ignore[list-item]

    with pytest.raises(PayloadValidationError) as exc_info:
        validate_resume_payload(raw)

    assert exc_info.value.code == "schema_invalid"


def test_not_found_is_explicit_and_does_not_invent_value() -> None:
    raw = valid_payload()
    raw["experience_2"] = {"status": "not_found", "value": None, "source": None}

    payload = validate_resume_payload(raw)

    assert payload.experience_2.status is FieldStatus.NOT_FOUND
    assert payload.experience_2.value is None
    assert payload.experience_2.source is None


def test_found_value_requires_source() -> None:
    raw = valid_payload()
    raw["experience_2"] = {"status": "found", "value": "Синтетический опыт", "source": None}

    with pytest.raises(PayloadValidationError):
        validate_resume_payload(raw)


def test_not_found_rejects_value_or_source() -> None:
    raw = valid_payload()
    raw["experience_2"] = {"status": "not_found", "value": "Придуманное значение", "source": None}

    with pytest.raises(PayloadValidationError):
        validate_resume_payload(raw)


def test_text_longer_than_contract_limit_returns_text_too_long() -> None:
    raw = valid_payload()
    raw["candidate_name"] = found("x" * (MAX_CANDIDATE_NAME_LENGTH + 1))

    with pytest.raises(TextTooLongError) as exc_info:
        validate_resume_payload(raw)

    assert exc_info.value.code == "text_too_long"
    assert exc_info.value.field_name == "candidate_name"
    assert exc_info.value.limit == MAX_CANDIDATE_NAME_LENGTH


def test_experience_longer_than_contract_limit_returns_text_too_long() -> None:
    raw = valid_payload()
    raw["experience_1"] = found("x" * (MAX_EXPERIENCE_LENGTH + 1))

    with pytest.raises(TextTooLongError) as exc_info:
        validate_resume_payload(raw)

    assert exc_info.value.code == "text_too_long"
    assert exc_info.value.field_name == "experience_1"
    assert exc_info.value.limit == MAX_EXPERIENCE_LENGTH


def test_unknown_field_is_rejected() -> None:
    raw = valid_payload()
    raw["unexpected"] = deepcopy(raw["candidate_name"])

    with pytest.raises(PayloadValidationError):
        validate_resume_payload(raw)


def test_title_is_not_accepted_from_llm_payload() -> None:
    raw = valid_payload()
    raw["title"] = found("Придуманный заголовок")

    with pytest.raises(PayloadValidationError):
        validate_resume_payload(raw)
