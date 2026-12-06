"""Тесты локальной CLI-точки входа."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import src.main
from src.agent import AgentResponseError
from src.main import main
from src.schemas import validate_resume_payload


PROJECT_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = PROJECT_ROOT / "templates" / "template_v2.pptx"


def found(value: str, pages: list[int] | None = None) -> dict[str, object]:
    return {
        "status": "found",
        "value": value,
        "source": {"pages": pages or [1], "evidence": "Синтетический фрагмент"},
    }


def payload() -> dict[str, object]:
    return {
        "candidate_name": found("Синтетическое имя"),
        "desired_position": found("ML Engineer"),
        "experience_1": found("Первый опыт", [2]),
        "experience_2": found("Второй опыт", [3]),
        "skills": found("Python, SQL"),
    }


def test_cli_creates_new_presentation(tmp_path: Path, capsys: object) -> None:
    input_path = tmp_path / "payload.json"
    output_path = tmp_path / "result.pptx"
    input_path.write_text(json.dumps(payload(), ensure_ascii=False), encoding="utf-8")

    exit_code = main(
        [
            "--input", str(input_path),
            "--template", str(TEMPLATE_PATH),
            "--output", str(output_path),
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 0
    assert output_path.is_file()
    assert captured.out == f"OK: {output_path}\n"


def test_cli_does_not_overwrite_existing_output(tmp_path: Path, capsys: object) -> None:
    input_path = tmp_path / "payload.json"
    output_path = tmp_path / "existing.pptx"
    input_path.write_text(json.dumps(payload(), ensure_ascii=False), encoding="utf-8")
    output_path.write_bytes(b"keep")

    exit_code = main(
        [
            "--input", str(input_path),
            "--template", str(TEMPLATE_PATH),
            "--output", str(output_path),
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 2
    assert output_path.read_bytes() == b"keep"
    assert captured.out == "ERROR: output_path_exists\n"


def test_cli_rejects_json_output_with_existing_json_input(tmp_path: Path, capsys: object) -> None:
    input_path = tmp_path / "payload.json"
    output_path = tmp_path / "result.pptx"
    json_output_path = tmp_path / "copy.json"
    input_path.write_text(json.dumps(payload(), ensure_ascii=False), encoding="utf-8")

    exit_code = main(
        [
            "--input", str(input_path),
            "--template", str(TEMPLATE_PATH),
            "--output", str(output_path),
            "--json-output", str(json_output_path),
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 2
    assert not output_path.exists()
    assert not json_output_path.exists()
    assert captured.out == "ERROR: input_invalid\n"


def test_cli_sends_pdf_to_agent_and_optionally_saves_json(
    tmp_path: Path,
    capsys: object,
    monkeypatch: object,
) -> None:
    pdf_path = tmp_path / "synthetic.pdf"
    output_path = tmp_path / "result.pptx"
    json_output_path = tmp_path / "result.json"
    pdf_path.write_bytes(b"synthetic PDF")

    monkeypatch.setattr(
        src.main,
        "extract_resume_payload",
        lambda _: validate_resume_payload(payload()),
    )

    exit_code = main(
        [
            "--pdf", str(pdf_path),
            "--template", str(TEMPLATE_PATH),
            "--output", str(output_path),
            "--json-output", str(json_output_path),
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 0
    assert output_path.is_file()
    assert json.loads(json_output_path.read_text(encoding="utf-8")) == payload()
    assert captured.out == f"OK: {output_path}\n"


@pytest.mark.parametrize(
    ("field_name", "field_payload", "expected_message"),
    [
        (
            "experience_2",
            {"status": "not_found", "value": None, "source": None},
            "ERROR: required_fields_unresolved: experience_2=not_found\n",
        ),
        (
            "desired_position",
            {
                "status": "ambiguous",
                "value": "Две синтетические должности",
                "source": {"pages": [1], "evidence": "Две синтетические должности"},
            },
            "ERROR: required_fields_unresolved: desired_position=ambiguous\n",
        ),
    ],
)
def test_cli_saves_valid_api_json_but_not_pptx_when_field_is_unresolved(
    tmp_path: Path,
    capsys: object,
    monkeypatch: object,
    field_name: str,
    field_payload: dict[str, object],
    expected_message: str,
) -> None:
    pdf_path = tmp_path / "synthetic.pdf"
    output_path = tmp_path / "result.pptx"
    json_output_path = tmp_path / "result.json"
    raw_payload = payload()
    raw_payload[field_name] = field_payload
    pdf_path.write_bytes(b"synthetic PDF")
    monkeypatch.setattr(
        src.main,
        "extract_resume_payload",
        lambda _: validate_resume_payload(raw_payload),
    )

    exit_code = main(
        [
            "--pdf", str(pdf_path),
            "--template", str(TEMPLATE_PATH),
            "--output", str(output_path),
            "--json-output", str(json_output_path),
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 2
    assert not output_path.exists()
    assert json.loads(json_output_path.read_text(encoding="utf-8")) == raw_payload
    assert captured.out == expected_message


def test_cli_explains_invalid_agent_response(tmp_path: Path, capsys: object, monkeypatch: object) -> None:
    pdf_path = tmp_path / "synthetic.pdf"
    output_path = tmp_path / "result.pptx"
    pdf_path.write_bytes(b"synthetic PDF")

    def fail(_: Path) -> object:
        raise AgentResponseError()

    monkeypatch.setattr(src.main, "extract_resume_payload", fail)

    exit_code = main(
        ["--pdf", str(pdf_path), "--template", str(TEMPLATE_PATH), "--output", str(output_path)]
    )

    captured = capsys.readouterr()
    assert exit_code == 2
    assert not output_path.exists()
    assert captured.out == (
        "ERROR: agent_response_invalid: ответ агента не является валидным JSON по контракту\n"
    )


def test_cli_explains_schema_error_without_creating_pptx(tmp_path: Path, capsys: object) -> None:
    input_path = tmp_path / "invalid.json"
    output_path = tmp_path / "result.pptx"
    raw_payload = payload()
    raw_payload["skills"] = {"status": "found", "value": "Python", "source": None}
    input_path.write_text(json.dumps(raw_payload, ensure_ascii=False), encoding="utf-8")

    exit_code = main(
        ["--input", str(input_path), "--template", str(TEMPLATE_PATH), "--output", str(output_path)]
    )

    captured = capsys.readouterr()
    assert exit_code == 2
    assert not output_path.exists()
    assert captured.out == "ERROR: schema_invalid: поле skills не содержит source\n"
