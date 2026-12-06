"""Локальный клиент Yandex AI Studio для извлечения JSON из PDF.

Клиент временно загружает PDF в Files API, передаёт его ``file_id`` в
Responses API и удаляет файл после запроса. Секреты читаются только из
переменных окружения.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Final

from src.schemas import ResumePayload, validate_resume_payload


AI_STUDIO_BASE_URL: Final = "https://ai.api.cloud.yandex.net/v1"
DEFAULT_PROMPT_PATH: Final = Path(__file__).resolve().parents[1] / "prompts" / "json_extraction_prompt.md"
# Files API accepts individual files up to 128 MiB.
MAX_PDF_BYTES: Final = 128 * 1024 * 1024
FILE_TTL_SECONDS: Final = 86_400
PAYLOAD_FIELD_NAMES: Final = (
    "candidate_name",
    "desired_position",
    "experience_1",
    "experience_2",
    "skills",
)


class AgentConfigurationError(ValueError):
    """Для вызова AI Studio не хватает безопасной локальной конфигурации."""

    code = "agent_config_invalid"


class AgentInputError(ValueError):
    """Локальный PDF не соответствует поддерживаемому входу клиента."""

    code = "agent_input_invalid"


class AgentRequestError(ValueError):
    """Responses API не вернул успешный ответ без раскрытия содержимого."""

    code = "agent_request_failed"


class AgentResponseError(ValueError):
    """Ответ модели не является валидным JSON по локальному контракту."""

    code = "agent_response_invalid"


def _required_environment(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise AgentConfigurationError(name)
    return value


def _read_pdf(pdf_path: str | Path) -> tuple[Path, bytes]:
    path = Path(pdf_path)
    if not path.is_file() or path.suffix.lower() != ".pdf":
        raise AgentInputError(str(path))

    content = path.read_bytes()
    if not content or len(content) > MAX_PDF_BYTES:
        raise AgentInputError(str(path))
    return path, content


def _response_text(response: object) -> str:
    text = getattr(response, "output_text", None)
    if not isinstance(text, str) or not text.strip():
        raise AgentResponseError()
    return text.strip()


def _json_text_without_code_fence(text: str) -> str:
    """Снимает только полную Markdown-обёртку JSON-ответа."""

    lines = text.strip().splitlines()
    if (
        len(lines) >= 2
        and lines[0].strip().lower() in {"```", "```json"}
        and lines[-1].strip() == "```"
    ):
        return "\n".join(lines[1:-1]).strip()
    return text.strip()


def _normalize_status_key(payload: dict[str, Any]) -> dict[str, Any]:
    """Исправляет наблюдавшееся написание ``_status`` только без неоднозначности."""

    normalized_payload = payload.copy()
    for field_name in PAYLOAD_FIELD_NAMES:
        field = normalized_payload.get(field_name)
        if not isinstance(field, dict) or "_status" not in field:
            continue
        if "status" in field:
            raise TypeError(f"{field_name} contains both status and _status")

        normalized_field = field.copy()
        normalized_field["status"] = normalized_field.pop("_status")
        normalized_payload[field_name] = normalized_field
    return normalized_payload


def extract_resume_payload(
    pdf_path: str | Path,
    *,
    prompt_path: str | Path = DEFAULT_PROMPT_PATH,
) -> ResumePayload:
    """Отправляет синтетический PDF в AI Studio и валидирует JSON-ответ.

    ``YANDEX_CLOUD_FOLDER_ID``, ``YANDEX_CLOUD_API_KEY`` и
    ``YANDEX_CLOUD_MODEL`` обязательны. Значения не возвращаются и не пишутся
    в сообщения об ошибках.
    """

    folder_id = _required_environment("YANDEX_CLOUD_FOLDER_ID")
    api_key = _required_environment("YANDEX_CLOUD_API_KEY")
    model = _required_environment("YANDEX_CLOUD_MODEL")
    path, pdf_bytes = _read_pdf(pdf_path)

    instructions = Path(prompt_path).read_text(encoding="utf-8")
    if not instructions.strip():
        raise AgentConfigurationError("prompt_path")

    try:
        import openai
    except ImportError as error:
        raise AgentConfigurationError("openai_package_missing") from error

    client = openai.OpenAI(
        api_key=api_key,
        base_url=AI_STUDIO_BASE_URL,
        project=folder_id,
    )
    try:
        uploaded_file = client.files.create(
            file=(path.name, pdf_bytes, "application/pdf"),
            purpose="user_data",
            expires_after={"anchor": "created_at", "seconds": FILE_TTL_SECONDS},
        )
        file_id = getattr(uploaded_file, "id", None)
        if not isinstance(file_id, str) or not file_id:
            raise ValueError("Files API returned no file ID")

        input_items: list[dict[str, Any]] = [
            {
                "role": "user",
                "content": [
                    {
                        "type": "input_text",
                        "text": "Обработай прикреплённый PDF.",
                    },
                    {
                        "type": "input_file",
                        "file_id": file_id,
                    },
                ],
            }
        ]
        try:
            response = client.responses.create(
                model=f"gpt://{folder_id}/{model}",
                instructions=instructions,
                input=input_items,
                store=False,
                max_output_tokens=2_000,
                temperature=0,
                text={"format": {"type": "json_object"}},
            )
        finally:
            client.files.delete(file_id)
    except Exception as error:
        raise AgentRequestError() from error

    try:
        raw_payload = json.loads(_json_text_without_code_fence(_response_text(response)))
        if not isinstance(raw_payload, dict):
            raise TypeError("JSON root must be an object")
        raw_payload = _normalize_status_key(raw_payload)
    except (json.JSONDecodeError, TypeError) as error:
        raise AgentResponseError() from error

    return validate_resume_payload(raw_payload)
