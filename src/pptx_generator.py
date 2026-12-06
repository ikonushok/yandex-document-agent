"""Проверка шаблона и детерминированное заполнение PPTX резюме.

Модуль не изменяет исходный шаблон: результат сохраняется только по явно
переданному пути.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
from typing import Any, Final, Mapping

from pptx import Presentation

from src.schemas import FieldStatus, ResumePayload, validate_resume_payload


EXPECTED_PLACEHOLDERS = frozenset(
    {
        "title",
        "candidate_name",
        "desired_position",
        "experience_1",
        "experience_2",
        "skills",
        "candidate_name_page",
        "desired_position_page",
        "experience_1_page",
        "experience_2_page",
        "skills_page",
    }
)

PLACEHOLDER_PATTERN = re.compile(r"{{([a-z][a-z0-9_]*)}}")
UNRESOLVED_MARKER_PATTERN = re.compile(r"{{[^{}]+}}")
VALUE_FIELD_NAMES: Final = (
    "candidate_name",
    "desired_position",
    "experience_1",
    "experience_2",
    "skills",
)
DEFAULT_SLIDE_TITLE: Final = "Резюме"
PAGE_PLACEHOLDER_FIELDS: Final = (
    "candidate_name",
    "desired_position",
    "experience_1",
    "experience_2",
    "skills",
)


@dataclass(frozen=True)
class TemplateInspection:
    """Результат проверки согласованного PPTX-шаблона."""

    placeholders: frozenset[str]
    slide_count: int


class TemplateValidationError(ValueError):
    """Шаблон не соответствует контракту локального генератора."""

    code = "template_invalid"

    def __init__(
        self,
        *,
        missing: frozenset[str] = frozenset(),
        unexpected: frozenset[str] = frozenset(),
    ) -> None:
        self.missing = missing
        self.unexpected = unexpected
        super().__init__(self.code)


class RequiredFieldsUnresolvedError(ValueError):
    """В шаблон нельзя подставить отсутствующие или неоднозначные сведения."""

    code = "required_fields_unresolved"

    def __init__(self, field_names: tuple[str, ...]) -> None:
        self.field_names = field_names
        super().__init__(self.code)


class ReplacementContractError(ValueError):
    """Набор значений не соответствует контракту текущего шаблона."""

    code = "replacement_contract_invalid"

    def __init__(
        self,
        *,
        missing: frozenset[str] = frozenset(),
        unexpected: frozenset[str] = frozenset(),
    ) -> None:
        self.missing = missing
        self.unexpected = unexpected
        super().__init__(self.code)


class OutputPathError(ValueError):
    """Путь результата небезопасен для сохранения PPTX."""

    code = "output_path_invalid"


class InputNotFoundError(FileNotFoundError):
    """Не найден необходимый входной файл шаблона."""

    code = "input_not_found"

    def __init__(self, path: Path) -> None:
        self.path = path
        super().__init__(self.code)


class PlaceholderUnresolvedError(ValueError):
    """После подстановки остались обязательные плейсхолдеры."""

    code = "placeholder_unresolved"

    def __init__(self, names: frozenset[str]) -> None:
        self.names = names
        super().__init__(self.code)


@dataclass(frozen=True)
class RenderedPresentationValidation:
    """Краткий отчёт успешной поствалидации без содержимого резюме."""

    slide_count: int
    checked_value_count: int


class RenderedPresentationValidationError(ValueError):
    """Сохранённый PPTX нельзя считать корректным результатом."""

    code = "output_invalid"

    def __init__(
        self,
        *,
        unresolved_markers: frozenset[str] = frozenset(),
        missing_value_count: int = 0,
    ) -> None:
        self.unresolved_markers = unresolved_markers
        self.missing_value_count = missing_value_count
        super().__init__(self.code)


def _shape_texts(shape: object) -> list[str]:
    """Возвращает текст из текстового блока или всех ячеек таблицы."""

    texts: list[str] = []
    if getattr(shape, "has_text_frame", False):
        texts.append(shape.text)
    if getattr(shape, "has_table", False):
        for row in shape.table.rows:
            for cell in row.cells:
                texts.append(cell.text)
    return texts


def _shape_text_frames(shape: object) -> list[object]:
    """Возвращает текстовые фреймы из фигуры и ячеек её таблицы."""

    frames: list[object] = []
    if getattr(shape, "has_text_frame", False):
        frames.append(shape.text_frame)
    if getattr(shape, "has_table", False):
        for row in shape.table.rows:
            for cell in row.cells:
                frames.append(cell.text_frame)
    return frames


def _replace_in_paragraph(paragraph: object, replacements: Mapping[str, str]) -> set[str]:
    """Заменяет известные маркеры, сохраняя свойства исходных текстовых runs."""

    runs = list(paragraph.runs)
    original = "".join(run.text for run in runs)
    matches = [
        match
        for match in PLACEHOLDER_PATTERN.finditer(original)
        if match.group(1) in replacements
    ]
    if not matches:
        return set()

    run_for_character = [
        run_index
        for run_index, run in enumerate(runs)
        for _ in run.text
    ]
    replacement_at_start = {match.start(): match for match in matches}
    marker_positions = {
        position
        for match in matches
        for position in range(match.start(), match.end())
    }
    updated_texts = ["" for _ in runs]

    for position, character in enumerate(original):
        run_index = run_for_character[position]
        match = replacement_at_start.get(position)
        if match is not None:
            updated_texts[run_index] += replacements[match.group(1)]
        if position not in marker_positions:
            updated_texts[run_index] += character

    for run, updated_text in zip(runs, updated_texts, strict=True):
        run.text = updated_text

    return {match.group(1) for match in matches}


def inspect_template(template_path: str | Path) -> TemplateInspection:
    """Открывает шаблон и проверяет ровно 11 ожидаемых плейсхолдеров.

    Плейсхолдеры ищутся как в текстовых блоках, так и в ячейках таблиц.
    Файл не изменяется.
    """

    path = Path(template_path)
    if not path.is_file():
        raise InputNotFoundError(path)

    presentation = Presentation(path)
    found: set[str] = set()
    for slide in presentation.slides:
        for shape in slide.shapes:
            for text in _shape_texts(shape):
                found.update(PLACEHOLDER_PATTERN.findall(text))

    placeholders = frozenset(found)
    missing = EXPECTED_PLACEHOLDERS - placeholders
    unexpected = placeholders - EXPECTED_PLACEHOLDERS
    if missing or unexpected:
        raise TemplateValidationError(missing=missing, unexpected=unexpected)

    return TemplateInspection(
        placeholders=placeholders,
        slide_count=len(presentation.slides),
    )


def build_replacements(payload: ResumePayload) -> dict[str, str]:
    """Собирает 11 значений для текущего шаблона без изменения исходных фактов.

    Резюме-шаблон не допускает пустых или неоднозначных обязательных полей.
    Поэтому ``not_found`` и ``ambiguous`` останавливают генерацию до работы с
    PPTX. Номера страниц уже нормализованы схемой данных.
    """

    unresolved = tuple(
        field_name
        for field_name in VALUE_FIELD_NAMES
        if getattr(payload, field_name).status is not FieldStatus.FOUND
    )
    if unresolved:
        raise RequiredFieldsUnresolvedError(unresolved)

    replacements: dict[str, str] = {"title": DEFAULT_SLIDE_TITLE}
    replacements.update({
        field_name: getattr(payload, field_name).value or ""
        for field_name in VALUE_FIELD_NAMES
    })
    for field_name in PAGE_PLACEHOLDER_FIELDS:
        source = getattr(payload, field_name).source
        if source is None:
            raise RequiredFieldsUnresolvedError((field_name,))
        replacements[f"{field_name}_page"] = ", ".join(
            str(page) for page in source.pages
        )

    return replacements


def replace_placeholders(
    presentation: Presentation,
    replacements: Mapping[str, str],
) -> frozenset[str]:
    """Подставляет значения в текстовые блоки и таблицы открытого шаблона.

    Функция ничего не сохраняет на диск. Если плейсхолдер разбит между
    несколькими текстовыми фрагментами, значение получает оформление первого
    фрагмента маркера; остальные фрагменты сохраняют своё оформление.
    """

    replacement_names = frozenset(replacements)
    missing = EXPECTED_PLACEHOLDERS - replacement_names
    unexpected = replacement_names - EXPECTED_PLACEHOLDERS
    if missing or unexpected:
        raise ReplacementContractError(missing=missing, unexpected=unexpected)

    replaced: set[str] = set()
    for slide in presentation.slides:
        for shape in slide.shapes:
            for text_frame in _shape_text_frames(shape):
                for paragraph in text_frame.paragraphs:
                    replaced.update(_replace_in_paragraph(paragraph, replacements))

    return frozenset(replaced)


def validate_rendered_presentation(
    output_path: str | Path,
    expected_values: Mapping[str, str],
) -> RenderedPresentationValidation:
    """Повторно открывает PPTX и проверяет результат детерминированной замены."""

    expected_names = frozenset(expected_values)
    missing = EXPECTED_PLACEHOLDERS - expected_names
    unexpected = expected_names - EXPECTED_PLACEHOLDERS
    if missing or unexpected:
        raise ReplacementContractError(missing=missing, unexpected=unexpected)

    path = Path(output_path)
    if not path.is_file():
        raise FileNotFoundError(path)

    try:
        presentation = Presentation(path)
    except Exception as error:
        raise RenderedPresentationValidationError() from error

    rendered_texts: list[str] = []
    for slide in presentation.slides:
        for shape in slide.shapes:
            for text_frame in _shape_text_frames(shape):
                rendered_texts.append(text_frame.text)

    rendered_content = "\n".join(rendered_texts)
    unresolved_markers = frozenset(UNRESOLVED_MARKER_PATTERN.findall(rendered_content))
    missing_value_count = sum(
        value not in rendered_content for value in expected_values.values()
    )
    if unresolved_markers or missing_value_count:
        raise RenderedPresentationValidationError(
            unresolved_markers=unresolved_markers,
            missing_value_count=missing_value_count,
        )

    return RenderedPresentationValidation(
        slide_count=len(presentation.slides),
        checked_value_count=len(expected_values),
    )


def render_resume_slide(
    payload: ResumePayload | Mapping[str, Any],
    template_path: str | Path,
    output_path: str | Path,
) -> Path:
    """Заполняет текущий шаблон и сохраняет новый PPTX по явному пути.

    Входной JSON валидируется до открытия шаблона. Исходный файл шаблона не
    перезаписывается: совпадающие пути отклоняются. Эта функция сохраняет
    результат и повторно открывает его для поствалидации.
    """

    typed_payload = (
        payload if isinstance(payload, ResumePayload) else validate_resume_payload(payload)
    )
    replacements = build_replacements(typed_payload)

    source = Path(template_path)
    target = Path(output_path)
    if source.resolve() == target.resolve():
        raise OutputPathError(OutputPathError.code)
    if not target.parent.is_dir():
        raise FileNotFoundError(target.parent)

    inspect_template(source)
    presentation = Presentation(source)
    replaced = replace_placeholders(presentation, replacements)
    unresolved = EXPECTED_PLACEHOLDERS - replaced
    if unresolved:
        raise PlaceholderUnresolvedError(unresolved)

    presentation.save(target)
    validate_rendered_presentation(target, replacements)
    return target
