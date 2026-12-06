"""Тесты локального клиента AI Studio без сетевых вызовов и секретов."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.agent import (
    AgentConfigurationError,
    AgentRequestError,
    _normalize_status_key,
    extract_resume_payload,
)
from src.schemas import TextTooLongError


def payload() -> dict[str, object]:
    def found(value: str, pages: list[int] | None = None) -> dict[str, object]:
        return {
            "status": "found",
            "value": value,
            "source": {"pages": pages or [1], "evidence": "Синтетический фрагмент"},
        }

    return {
        "candidate_name": found("Синтетическое имя"),
        "desired_position": found("ML Engineer"),
        "experience_1": found("Первый опыт"),
        "experience_2": found("Второй опыт", [2]),
        "skills": found("Python, SQL", [2]),
    }


def test_extract_resume_payload_sends_pdf_and_validates_response(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pdf_path = tmp_path / "synthetic.pdf"
    prompt_path = tmp_path / "prompt.md"
    pdf_path.write_bytes(b"synthetic PDF bytes")
    prompt_path.write_text("Return JSON only", encoding="utf-8")
    monkeypatch.setenv("YANDEX_CLOUD_FOLDER_ID", "folder-id")
    monkeypatch.setenv("YANDEX_CLOUD_API_KEY", "secret-not-printed")
    monkeypatch.setenv("YANDEX_CLOUD_MODEL", "test-model")

    calls: list[dict[str, object]] = []

    class FakeFiles:
        def create(self, **kwargs: object) -> object:
            calls.append({"files.create": kwargs})
            return SimpleNamespace(id="synthetic-file-id")

        def delete(self, file_id: str) -> None:
            calls.append({"files.delete": file_id})

    class FakeResponses:
        def create(self, **kwargs: object) -> object:
            calls.append(kwargs)
            return SimpleNamespace(
                output_text=f"```\n{json.dumps(payload(), ensure_ascii=False)}\n```"
            )

    class FakeOpenAI:
        def __init__(self, **kwargs: object) -> None:
            self.files = FakeFiles()
            self.responses = FakeResponses()

    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=FakeOpenAI))

    result = extract_resume_payload(pdf_path, prompt_path=prompt_path)

    assert result.candidate_name.value == "Синтетическое имя"
    upload = calls[0]["files.create"]  # type: ignore[index]
    assert upload["file"] == ("synthetic.pdf", b"synthetic PDF bytes", "application/pdf")
    assert upload["purpose"] == "user_data"
    assert upload["expires_after"] == {"anchor": "created_at", "seconds": 86_400}
    response = calls[1]
    assert response["model"] == "gpt://folder-id/test-model"
    assert response["store"] is False
    assert response["temperature"] == 0
    assert response["text"] == {"format": {"type": "json_object"}}
    content = response["input"][0]["content"]  # type: ignore[index]
    assert content[1] == {"type": "input_file", "file_id": "synthetic-file-id"}
    assert calls[2] == {"files.delete": "synthetic-file-id"}


def test_normalize_status_key_accepts_observed_underscore_variant() -> None:
    raw_payload = payload()
    for field in raw_payload.values():
        field["_status"] = field.pop("status")  # type: ignore[index]

    normalized_payload = _normalize_status_key(raw_payload)

    for field in normalized_payload.values():
        assert field["status"] == "found"  # type: ignore[index]
        assert "_status" not in field  # type: ignore[operator]


def test_normalize_status_key_rejects_two_status_spellings() -> None:
    raw_payload = payload()
    raw_payload["skills"]["_status"] = "found"  # type: ignore[index]

    with pytest.raises(TypeError, match="both status"):
        _normalize_status_key(raw_payload)


def test_extract_resume_payload_requires_model_configuration(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pdf_path = tmp_path / "synthetic.pdf"
    pdf_path.write_bytes(b"synthetic PDF bytes")
    monkeypatch.setenv("YANDEX_CLOUD_FOLDER_ID", "folder-id")
    monkeypatch.setenv("YANDEX_CLOUD_API_KEY", "secret-not-printed")
    monkeypatch.delenv("YANDEX_CLOUD_MODEL", raising=False)

    with pytest.raises(AgentConfigurationError) as exc_info:
        extract_resume_payload(pdf_path)

    assert exc_info.value.code == "agent_config_invalid"


def test_extract_resume_payload_deletes_file_after_response_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pdf_path = tmp_path / "synthetic.pdf"
    pdf_path.write_bytes(b"synthetic PDF bytes")
    monkeypatch.setenv("YANDEX_CLOUD_FOLDER_ID", "folder-id")
    monkeypatch.setenv("YANDEX_CLOUD_API_KEY", "secret-not-printed")
    monkeypatch.setenv("YANDEX_CLOUD_MODEL", "test-model")

    deleted_file_ids: list[str] = []

    class FakeFiles:
        def create(self, **kwargs: object) -> object:
            return SimpleNamespace(id="synthetic-file-id")

        def delete(self, file_id: str) -> None:
            deleted_file_ids.append(file_id)

    class FakeResponses:
        def create(self, **kwargs: object) -> object:
            raise RuntimeError("synthetic API failure")

    class FakeOpenAI:
        def __init__(self, **kwargs: object) -> None:
            self.files = FakeFiles()
            self.responses = FakeResponses()

    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=FakeOpenAI))

    with pytest.raises(AgentRequestError):
        extract_resume_payload(pdf_path)

    assert deleted_file_ids == ["synthetic-file-id"]


def test_extract_resume_payload_preserves_schema_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pdf_path = tmp_path / "synthetic.pdf"
    prompt_path = tmp_path / "prompt.md"
    pdf_path.write_bytes(b"synthetic PDF bytes")
    prompt_path.write_text("Return JSON only", encoding="utf-8")
    monkeypatch.setenv("YANDEX_CLOUD_FOLDER_ID", "folder-id")
    monkeypatch.setenv("YANDEX_CLOUD_API_KEY", "secret-not-printed")
    monkeypatch.setenv("YANDEX_CLOUD_MODEL", "test-model")

    invalid_payload = payload()
    invalid_payload["experience_1"]["value"] = "x" * 301  # type: ignore[index]

    class FakeFiles:
        def create(self, **kwargs: object) -> object:
            return SimpleNamespace(id="synthetic-file-id")

        def delete(self, file_id: str) -> None:
            pass

    class FakeResponses:
        def create(self, **kwargs: object) -> object:
            return SimpleNamespace(output_text=json.dumps(invalid_payload, ensure_ascii=False))

    class FakeOpenAI:
        def __init__(self, **kwargs: object) -> None:
            self.files = FakeFiles()
            self.responses = FakeResponses()

    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=FakeOpenAI))

    with pytest.raises(TextTooLongError) as exc_info:
        extract_resume_payload(pdf_path, prompt_path=prompt_path)

    assert exc_info.value.code == "text_too_long"
