"""Тесты инспекции неизменяемого PPTX-шаблона."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from pptx import Presentation
from pptx.util import Inches

from src.pptx_generator import (
    EXPECTED_PLACEHOLDERS,
    InputNotFoundError,
    OutputPathError,
    ReplacementContractError,
    RequiredFieldsUnresolvedError,
    RenderedPresentationValidationError,
    TemplateValidationError,
    build_replacements,
    inspect_template,
    render_resume_slide,
    replace_placeholders,
    validate_rendered_presentation,
)
from src.schemas import validate_resume_payload


PROJECT_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = PROJECT_ROOT / "templates" / "template_v2.pptx"


def found(value: str, pages: list[int] | None = None) -> dict[str, object]:
    return {
        "status": "found",
        "value": value,
        "source": {"pages": pages or [1], "evidence": "Синтетический фрагмент"},
    }


def valid_payload() -> dict[str, object]:
    return {
        "candidate_name": found("Синтетическое имя", [1, 3]),
        "desired_position": found("ML Engineer", [1]),
        "experience_1": found("Первый опыт", [2]),
        "experience_2": found("Второй опыт", [3]),
        "skills": found("Python, SQL", [1, 3]),
    }


def presentation_snapshot(path: Path) -> tuple[tuple[tuple[object, ...], ...], ...]:
    """Снимок видимой текстовой структуры без служебных идентификаторов OOXML."""

    presentation = Presentation(path)
    slides: list[tuple[tuple[object, ...], ...]] = []
    for slide in presentation.slides:
        shapes: list[tuple[object, ...]] = []
        for shape in slide.shapes:
            geometry = (shape.shape_type, shape.left, shape.top, shape.width, shape.height)
            if shape.has_table:
                table_text = tuple(
                    tuple(cell.text for cell in row.cells) for row in shape.table.rows
                )
                shapes.append(("table", *geometry, len(shape.table.rows), len(shape.table.columns), table_text))
            elif shape.has_text_frame:
                shapes.append(("text", *geometry, shape.text))
            else:
                shapes.append(("shape", *geometry))
        slides.append(tuple(shapes))
    return tuple(slides)


def test_current_template_contains_exact_contract_placeholders() -> None:
    inspection = inspect_template(TEMPLATE_PATH)

    assert inspection.slide_count == 1
    assert inspection.placeholders == EXPECTED_PLACEHOLDERS


def test_inspect_template_returns_input_not_found_for_missing_file(tmp_path: Path) -> None:
    missing_path = tmp_path / "missing_template.pptx"

    with pytest.raises(InputNotFoundError) as exc_info:
        inspect_template(missing_path)

    assert exc_info.value.code == "input_not_found"


def test_placeholder_in_table_cell_is_detected(tmp_path: Path) -> None:
    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[6])
    table = slide.shapes.add_table(1, 1, Inches(1), Inches(1), Inches(4), Inches(1))
    table.table.cell(0, 0).text = "{{title}}"
    path = tmp_path / "incomplete_template.pptx"
    presentation.save(path)

    with pytest.raises(TemplateValidationError) as exc_info:
        inspect_template(path)

    assert exc_info.value.missing == EXPECTED_PLACEHOLDERS - {"title"}
    assert exc_info.value.unexpected == frozenset()


def test_unexpected_legacy_placeholder_is_rejected(tmp_path: Path) -> None:
    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[6])
    text_box = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(4), Inches(1))
    text_box.text_frame.text = "{{source_page}}"
    path = tmp_path / "legacy_template.pptx"
    presentation.save(path)

    with pytest.raises(TemplateValidationError) as exc_info:
        inspect_template(path)

    assert exc_info.value.unexpected == {"source_page"}


def test_build_replacements_preserves_values_and_formats_pages() -> None:
    replacements = build_replacements(validate_resume_payload(valid_payload()))

    assert replacements == {
        "title": "Резюме",
        "candidate_name": "Синтетическое имя",
        "desired_position": "ML Engineer",
        "experience_1": "Первый опыт",
        "experience_2": "Второй опыт",
        "skills": "Python, SQL",
        "candidate_name_page": "1, 3",
        "desired_position_page": "1",
        "experience_1_page": "2",
        "experience_2_page": "3",
        "skills_page": "1, 3",
    }


def test_build_replacements_rejects_not_found_required_field() -> None:
    raw = valid_payload()
    raw["skills"] = {"status": "not_found", "value": None, "source": None}

    with pytest.raises(RequiredFieldsUnresolvedError) as exc_info:
        build_replacements(validate_resume_payload(raw))

    assert exc_info.value.code == "required_fields_unresolved"
    assert exc_info.value.field_names == ("skills",)


def test_build_replacements_rejects_ambiguous_required_field() -> None:
    raw = valid_payload()
    raw["candidate_name"] = {
        "status": "ambiguous",
        "value": "Иванов или Петров",
        "source": {"pages": [1], "evidence": "Два кандидата"},
    }

    with pytest.raises(RequiredFieldsUnresolvedError) as exc_info:
        build_replacements(validate_resume_payload(raw))

    assert exc_info.value.field_names == ("candidate_name",)


def test_replace_placeholders_updates_text_box_and_table_cell() -> None:
    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[6])
    text_box = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(4), Inches(1))
    text_box.text_frame.text = "{{title}}"
    table = slide.shapes.add_table(1, 2, Inches(1), Inches(2), Inches(6), Inches(1))
    table.table.cell(0, 0).text = "{{candidate_name}}"
    table.table.cell(0, 1).text = "Страница: {{candidate_name_page}}"
    replacements = build_replacements(validate_resume_payload(valid_payload()))

    replaced = replace_placeholders(presentation, replacements)

    assert {"title", "candidate_name", "candidate_name_page"} <= replaced
    assert text_box.text == "Резюме"
    assert table.table.cell(0, 0).text == "Синтетическое имя"
    assert table.table.cell(0, 1).text == "Страница: 1, 3"


def test_replace_placeholders_handles_marker_split_between_runs() -> None:
    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[6])
    paragraph = slide.shapes.add_textbox(
        Inches(1), Inches(1), Inches(4), Inches(1)
    ).text_frame.paragraphs[0]
    paragraph.add_run().text = "{{candidate_"
    paragraph.add_run().text = "name}}"
    replacements = build_replacements(validate_resume_payload(valid_payload()))

    replace_placeholders(presentation, replacements)

    assert paragraph.text == "Синтетическое имя"


def test_replace_placeholders_rejects_incomplete_replacement_mapping() -> None:
    presentation = Presentation()
    replacements = build_replacements(validate_resume_payload(valid_payload()))
    replacements.pop("skills_page")

    with pytest.raises(ReplacementContractError) as exc_info:
        replace_placeholders(presentation, replacements)

    assert exc_info.value.missing == {"skills_page"}


def test_render_resume_slide_saves_new_file_without_changing_template(
    tmp_path: Path,
) -> None:
    template_hash_before = hashlib.sha256(TEMPLATE_PATH.read_bytes()).hexdigest()
    output_path = tmp_path / "filled_resume.pptx"

    result = render_resume_slide(valid_payload(), TEMPLATE_PATH, output_path)

    assert result == output_path
    assert output_path.is_file()
    assert output_path.stat().st_size > 0
    assert hashlib.sha256(TEMPLATE_PATH.read_bytes()).hexdigest() == template_hash_before


def test_render_resume_slide_validates_payload_before_opening_template(
    tmp_path: Path,
) -> None:
    raw = valid_payload()
    raw["skills"] = {"status": "not_found", "value": None, "source": None}

    with pytest.raises(RequiredFieldsUnresolvedError):
        render_resume_slide(raw, tmp_path / "missing_template.pptx", tmp_path / "result.pptx")


def test_render_resume_slide_rejects_overwriting_template() -> None:
    with pytest.raises(OutputPathError) as exc_info:
        render_resume_slide(valid_payload(), TEMPLATE_PATH, TEMPLATE_PATH)

    assert exc_info.value.code == "output_path_invalid"


def test_render_resume_slide_is_idempotent_by_content_and_structure(
    tmp_path: Path,
) -> None:
    first_output = render_resume_slide(valid_payload(), TEMPLATE_PATH, tmp_path / "first.pptx")
    second_output = render_resume_slide(valid_payload(), TEMPLATE_PATH, tmp_path / "second.pptx")

    assert presentation_snapshot(first_output) == presentation_snapshot(second_output)


def test_validate_rendered_presentation_reopens_and_checks_output(
    tmp_path: Path,
) -> None:
    output_path = render_resume_slide(valid_payload(), TEMPLATE_PATH, tmp_path / "result.pptx")
    expected_values = build_replacements(validate_resume_payload(valid_payload()))

    validation = validate_rendered_presentation(output_path, expected_values)

    assert validation.slide_count == 1
    assert validation.checked_value_count == 11


def test_validate_rendered_presentation_rejects_unresolved_marker(tmp_path: Path) -> None:
    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[6])
    slide.shapes.add_textbox(Inches(1), Inches(1), Inches(4), Inches(1)).text_frame.text = (
        "{{unexpected_marker}}"
    )
    output_path = tmp_path / "unresolved.pptx"
    presentation.save(output_path)
    expected_values = build_replacements(validate_resume_payload(valid_payload()))

    with pytest.raises(RenderedPresentationValidationError) as exc_info:
        validate_rendered_presentation(output_path, expected_values)

    assert exc_info.value.unresolved_markers == {"{{unexpected_marker}}"}


def test_validate_rendered_presentation_rejects_unreadable_file(tmp_path: Path) -> None:
    output_path = tmp_path / "broken.pptx"
    output_path.write_bytes(b"not a PPTX archive")
    expected_values = build_replacements(validate_resume_payload(valid_payload()))

    with pytest.raises(RenderedPresentationValidationError) as exc_info:
        validate_rendered_presentation(output_path, expected_values)

    assert exc_info.value.code == "output_invalid"
