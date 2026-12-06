"""Локальная точка входа для детерминированной генерации PPTX из JSON."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from src.pptx_generator import render_resume_slide


def build_parser() -> argparse.ArgumentParser:
    """Создаёт CLI с явными путями входа, шаблона и результата."""

    parser = argparse.ArgumentParser(
        description="Создать PPTX из валидного JSON и существующего шаблона."
    )
    parser.add_argument("--input", type=Path, required=True, help="Путь к JSON от агента")
    parser.add_argument("--template", type=Path, required=True, help="Путь к PPTX-шаблону")
    parser.add_argument("--output", type=Path, required=True, help="Путь для нового PPTX")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Валидирует JSON и сохраняет новый PPTX; возвращает код процесса."""

    args = build_parser().parse_args(argv)
    if args.output.exists():
        print("ERROR: output_path_exists")
        return 2

    try:
        payload = json.loads(args.input.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("JSON root must be an object")
        result = render_resume_slide(payload, args.template, args.output)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"ERROR: {getattr(error, 'code', 'input_invalid')}")
        return 2

    print(f"OK: {result}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
