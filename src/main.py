"""Локальная точка входа для детерминированной генерации PPTX из JSON."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Sequence

from src.agent import AgentConfigurationError, AgentInputError, AgentRequestError, AgentResponseError, extract_resume_payload
from src.pptx_generator import RequiredFieldsUnresolvedError, render_resume_slide
from src.schemas import PayloadValidationError, TextTooLongError


def build_parser() -> argparse.ArgumentParser:
    """Создаёт CLI с явными путями входа, шаблона и результата."""

    parser = argparse.ArgumentParser(
        description="Создать PPTX из валидного JSON и существующего шаблона."
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--input", type=Path, help="Путь к JSON от агента")
    source.add_argument("--pdf", type=Path, help="PDF для отправки в AI Studio")
    parser.add_argument("--template", type=Path, required=True, help="Путь к PPTX-шаблону")
    parser.add_argument("--output", type=Path, required=True, help="Путь для нового PPTX")
    parser.add_argument(
        "--json-output",
        type=Path,
        help="Необязательный новый путь для сохранения валидированного JSON из AI Studio",
    )
    return parser


def _write_json_output(payload: dict[str, Any], output_path: Path) -> None:
    """Сохраняет уже валидированный ответ API без создания PPTX."""

    output_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _schema_error_detail(error: PayloadValidationError) -> str:
    """Возвращает безопасную диагностическую причину без данных документа."""

    first_error = error.errors[0] if error.errors else {}
    location = tuple(str(item) for item in first_error.get("loc", ()))
    message = str(first_error.get("msg", ""))
    if (
        (len(location) >= 2 and location[1] == "source")
        or "must contain source" in message
    ) and location:
        return f"поле {location[0]} не содержит source"
    if location:
        return f"поле {location[0]} не соответствует JSON-контракту"
    return "ответ не соответствует JSON-контракту"


def _error_message(error: Exception, payload: dict[str, Any] | None) -> str:
    """Преобразует внутренние ошибки в короткие безопасные сообщения CLI."""

    if isinstance(error, RequiredFieldsUnresolvedError):
        statuses: list[str] = []
        for field_name in error.field_names:
            field = payload.get(field_name) if payload is not None else None
            if isinstance(field, dict) and isinstance(field.get("status"), str):
                statuses.append(f"{field_name}={field['status']}")
        detail = ", ".join(statuses)
        return f"{error.code}: {detail}" if detail else error.code
    if isinstance(error, AgentResponseError):
        return f"{error.code}: ответ агента не является валидным JSON по контракту"
    if isinstance(error, PayloadValidationError):
        return f"{error.code}: {_schema_error_detail(error)}"
    if isinstance(error, TextTooLongError):
        return f"{error.code}: поле {error.field_name} превышает лимит {error.limit}"
    return getattr(error, "code", "input_invalid")


def main(argv: Sequence[str] | None = None) -> int:
    """Валидирует JSON и сохраняет новый PPTX; возвращает код процесса."""

    args = build_parser().parse_args(argv)
    if args.input is not None and args.json_output is not None:
        print("ERROR: input_invalid")
        return 2
    if args.output.exists() or (args.json_output is not None and args.json_output.exists()):
        print("ERROR: output_path_exists")
        return 2

    payload: dict[str, Any] | None = None
    try:
        if args.input is not None:
            payload = json.loads(args.input.read_text(encoding="utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("JSON root must be an object")
        else:
            payload = extract_resume_payload(args.pdf).model_dump(mode="json")
        result = render_resume_slide(payload, args.template, args.output)
        if args.json_output is not None:
            _write_json_output(payload, args.json_output)
    except RequiredFieldsUnresolvedError as error:
        if args.pdf is not None and args.json_output is not None and payload is not None:
            _write_json_output(payload, args.json_output)
        print(f"ERROR: {_error_message(error, payload)}")
        return 2
    except (
        AgentConfigurationError,
        AgentInputError,
        AgentRequestError,
        AgentResponseError,
        OSError,
        ValueError,
        json.JSONDecodeError,
    ) as error:
        print(f"ERROR: {_error_message(error, payload)}")
        return 2

    print(f"OK: {result}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
