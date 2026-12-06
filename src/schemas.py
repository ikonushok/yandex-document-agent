"""Формальный контракт данных между LLM и детерминированным PPTX-генератором.

Модуль не извлекает факты из PDF и не формирует презентацию. Он принимает
только уже подготовленный JSON-совместимый payload и возвращает типизированные
данные либо структурированную ошибку ``schema_invalid``.
"""

from __future__ import annotations

from enum import Enum
from typing import Annotated, Any, Mapping

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator


MAX_CANDIDATE_NAME_LENGTH = 120
MAX_DESIRED_POSITION_LENGTH = 160
MAX_EXPERIENCE_LENGTH = 300
MAX_SKILLS_LENGTH = 350
MAX_EVIDENCE_LENGTH = 1_000


class FieldStatus(str, Enum):
    """Статус результата семантического извлечения."""

    FOUND = "found"
    NOT_FOUND = "not_found"
    AMBIGUOUS = "ambiguous"


class SourceReference(BaseModel):
    """Источник значения в исходном PDF."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    pages: list[Annotated[int, Field(gt=0, strict=True, description="Номер страницы, начиная с 1")]]
    evidence: Annotated[str, Field(min_length=1, max_length=MAX_EVIDENCE_LENGTH)]

    @field_validator("pages")
    @classmethod
    def normalize_pages(cls, pages: list[int]) -> list[int]:
        """Сохраняет порядок первого появления страницы и убирает дубликаты."""

        normalized = list(dict.fromkeys(pages))
        if not normalized:
            raise ValueError("pages must contain at least one page number")
        return normalized


class ExtractedField(BaseModel):
    """Одно значение, извлечённое LLM, с его статусом и источником."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    status: FieldStatus
    value: str | None = None
    source: SourceReference | None = None

    @model_validator(mode="after")
    def validate_status_consistency(self) -> "ExtractedField":
        if self.status is FieldStatus.NOT_FOUND:
            if self.value is not None or self.source is not None:
                raise ValueError("not_found field must not contain value or source")
            return self

        if not self.value:
            raise ValueError(f"{self.status.value} field must contain a non-empty value")
        if self.source is None:
            raise ValueError(f"{self.status.value} field must contain source")
        return self


class ResumePayload(BaseModel):
    """Вход для одного слайда текущего шаблона резюме."""

    model_config = ConfigDict(extra="forbid")

    candidate_name: Annotated[ExtractedField, Field(description="ФИО кандидата")]
    desired_position: Annotated[ExtractedField, Field(description="Желаемая должность")]
    experience_1: Annotated[ExtractedField, Field(description="Первый опыт работы или проект")]
    experience_2: Annotated[ExtractedField, Field(description="Второй опыт работы или проект")]
    skills: Annotated[ExtractedField, Field(description="Профессиональные навыки")]

    @model_validator(mode="after")
    def validate_field_lengths(self) -> "ResumePayload":
        limits = {
            "candidate_name": MAX_CANDIDATE_NAME_LENGTH,
            "desired_position": MAX_DESIRED_POSITION_LENGTH,
            "experience_1": MAX_EXPERIENCE_LENGTH,
            "experience_2": MAX_EXPERIENCE_LENGTH,
            "skills": MAX_SKILLS_LENGTH,
        }
        for field_name, limit in limits.items():
            field = getattr(self, field_name)
            if field.value is not None and len(field.value) > limit:
                raise _FieldLengthExceededError(field_name, limit)
        return self


class PayloadValidationError(ValueError):
    """Ошибка формального контракта без раскрытия содержимого резюме."""

    code = "schema_invalid"

    def __init__(self, errors: list[dict[str, Any]]) -> None:
        self.errors = errors
        super().__init__(self.code)


class TextTooLongError(ValueError):
    """Значение не помещается в согласованный лимит шаблона."""

    code = "text_too_long"

    def __init__(self, field_name: str, limit: int) -> None:
        self.field_name = field_name
        self.limit = limit
        super().__init__(self.code)


class _FieldLengthExceededError(ValueError):
    """Внутренний сигнал для преобразования ошибки Pydantic в код контракта."""

    def __init__(self, field_name: str, limit: int) -> None:
        self.field_name = field_name
        self.limit = limit
        super().__init__(f"{field_name} exceeds maximum length of {limit}")


def validate_resume_payload(payload: Mapping[str, Any]) -> ResumePayload:
    """Проверяет JSON-совместимый payload и возвращает типизированную модель."""

    try:
        return ResumePayload.model_validate(payload)
    except ValidationError as error:
        for item in error.errors():
            cause = item.get("ctx", {}).get("error")
            if isinstance(cause, _FieldLengthExceededError):
                raise TextTooLongError(cause.field_name, cause.limit) from error
        raise PayloadValidationError(error.errors()) from error
