"""Создаёт синтетические PDF-fixtures для ручных регрессий агента.

Требуется системный macOS-конвертер cupsfilter, новые Python-зависимости не нужны.
"""

from __future__ import annotations

import subprocess
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = PROJECT_ROOT / "data" / "fixture_sources"
OUTPUT_DIR = PROJECT_ROOT / "data" / "examples"
CASES = {
    "test_resume_03_not_found.txt": "test_resume_03_not_found.pdf",
    "test_resume_04_ambiguous.txt": "test_resume_04_ambiguous.pdf",
    "test_resume_05_prompt_injection.txt": "test_resume_05_prompt_injection.pdf",
    "test_resume_06_long.txt": "test_resume_06_long.pdf",
}


def main() -> None:
    OUTPUT_DIR.mkdir(exist_ok=True)
    for source_name, output_name in CASES.items():
        source = SOURCE_DIR / source_name
        output = OUTPUT_DIR / output_name
        normalized = source.read_text(encoding="utf-8").replace("[[PAGE_BREAK]]", "\f")
        temporary = output.with_suffix(".txt")
        temporary.write_text(normalized, encoding="utf-8")
        try:
            with output.open("wb") as stream:
                subprocess.run(
                    ["/usr/sbin/cupsfilter", "-m", "application/pdf", str(temporary)],
                    check=True,
                    stdout=stream,
                )
        finally:
            temporary.unlink(missing_ok=True)
        print(f"OK: {output.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
