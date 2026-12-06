"""Тесты локальной CLI-точки входа."""

from __future__ import annotations

import json
from pathlib import Path

import src.main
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
