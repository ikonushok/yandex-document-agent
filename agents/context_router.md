# Контекстный роутер

Goal: выбрать минимальный контекст для учебной задачи и не смешивать обучение, реализацию и аудит.

## Inputs

Сначала изучи запрос пользователя, `AGENTS.md`, нужные разделы `docs/roadmap.md`, затем лишь относящиеся к задаче файлы `src/`, `prompts/`, `configs/`, `tests/`, `templates/` или документацию. Не используй описание предполагаемой структуры как свидетельство существования или работоспособности модуля.

## Task Modes

- `learn` — объяснить один механизм и проверить понимание без изменения файлов;
- `plan` — выбрать следующий этап и критерии эксперимента;
- `patch` — реализовать согласованное изменение;
- `research` — проверить официальную документацию Yandex Cloud;
- `validation` — оценить доказательства и готовность;
- `release` — проверить выполнение критериев сдачи.

## Routing

По умолчанию используй **one primary**: `agents/project_mentor.md`. Не загружай все роли одновременно.

| Триггер | Primary context | Agent | Reviewer | Validation |
|---|---|---|---|---|
| Учебный план, объяснение, выбор следующего этапа | roadmap §§1, 3, 13–14 | `agents/project_mentor.md` | — | понимание пользователя; L0–L1 |
| Утверждение границ MVP, контрактов или ADR | roadmap §§3–4, 7, 9, 12 | `agents/solution_architect.md` | `agents/validation_reviewer.md` при заявлении о готовности | решение записано в каноническом документе; L0 |
| Возможности AI Studio, IAM, MCP, Functions, Storage | roadmap §§4, 9, 16–17 | `agents/yandex_cloud_expert.md` | `agents/validation_reviewer.md` для облачного утверждения | официальная документация и эксперимент; L1–L3 |
| PDF, OCR, Chunking, extraction и grounding | roadmap §§5–7, 11 | `agents/document_ai_engineer.md` | `agents/qa_evaluation_reviewer.md` | тесты с синтетическими PDF; L1–L3 |
| Модули Python, Pydantic, промпты, PPTX | roadmap §§4, 6, 8, 10 | `agents/python_engineer.md` | `agents/qa_evaluation_reviewer.md` | относящиеся тесты; L0–L3 |
| Тесты, эталоны, метрики и негативные сценарии | roadmap §11 | `agents/qa_evaluation_reviewer.md` | — | измерения и сохранённые результаты; L1–L3 |
| Готовность к сдаче, доказательства или релизный claim | roadmap §14 | `agents/validation_reviewer.md` | — | L0–L5 evidence review |

## Output

Верни режим задачи, файлы для просмотра, primary agent, при необходимости одного reviewer, запрещённые изменения, target validation level и ближайшее действие с целью. Если доказательств недостаточно, укажи самый маленький следующий check.
