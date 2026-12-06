"""Локальная точка входа для детерминированной генерации PPTX из JSON."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from src.agent import AgentConfigurationError, AgentInputError, AgentRequestError, AgentResponseError, extract_resume_payload
from src.pptx_generator import render_resume_slide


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


def main(argv: Sequence[str] | None = None) -> int:
    """Валидирует JSON и сохраняет новый PPTX; возвращает код процесса."""

    args = build_parser().parse_args(argv)
    if args.input is not None and args.json_output is not None:
        print("ERROR: input_invalid")
        return 2
    if args.output.exists() or (args.json_output is not None and args.json_output.exists()):
        print("ERROR: output_path_exists")
        return 2

    try:
        if args.input is not None:
            payload = json.loads(args.input.read_text(encoding="utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("JSON root must be an object")
        else:
            payload = extract_resume_payload(args.pdf).model_dump(mode="json")
        result = render_resume_slide(payload, args.template, args.output)
        if args.json_output is not None:
            args.json_output.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
    except (
        AgentConfigurationError,
        AgentInputError,
        AgentRequestError,
        AgentResponseError,
        OSError,
        ValueError,
        json.JSONDecodeError,
    ) as error:
        print(f"ERROR: {getattr(error, 'code', 'input_invalid')}")
        return 2

    print(f"OK: {result}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
