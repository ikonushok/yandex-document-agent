# Yandex Document Agent

![Схема pipeline PDF → JSON → PPTX](assets/yandex-document-agent-hero.png)

Учебный гибридный MVP: синтетический PDF резюме проходит через Yandex AI Studio, преобразуется в проверяемый JSON и заполняет редактируемый PPTX по готовому шаблону.

## Что уже работает

| Возможность | Статус |
|---|---|
| Агент Yandex AI Studio и аутентификация API | Подтверждены |
| PDF → Files/Responses API → структурированный JSON | Реализовано |
| Pydantic-валидация JSON | Реализована |
| JSON → редактируемый PPTX | Реализовано |
| Сквозной запуск через CLI | Подтверждён на синтетических PDF |
| Негативные сценарии и prompt injection | Проверены сохранёнными регрессионными результатами на синтетических PDF |

Последние подтверждённые результаты:

- `39 passed in 0.21s`;
- `PASS: 4 agent regression cases`;
- финальный запуск `test_resume_01.pdf → API → JSON → PPTX` успешно создал `outputs/api_resume_01_final.pptx`;
- созданный PPTX вручную проверен: он редактируем и визуально корректен.

## Как устроен pipeline

```mermaid
flowchart LR
    PDF["Синтетический PDF"] --> API["Yandex AI Studio API"]
    API --> JSON["Структурированный JSON"]
    JSON --> VALIDATE["Pydantic-валидация"]
    VALIDATE --> PPTX["Детерминированный генератор"]
    PPTX --> RESULT["Редактируемый PPTX"]
```

Модель извлекает факты и их источники. Локальный Python-код валидирует ответ, заполняет шаблон и проверяет сохранённый PPTX. Шаблон и код генерации не передаются модели.

## Быстрый запуск

Установите зависимости:

```bash
python3 -m pip install -r requirements.txt
```

Создайте PPTX из сохранённого JSON:

```bash
RUN_ID=$(date +%Y%m%d_%H%M%S)

python3 -m src.main \
  --input data/examples/extracted_data_test_resume_01.json \
  --template templates/template_v2.pptx \
  --output "outputs/resume_01_${RUN_ID}.pptx"
```

`--output` всегда должен указывать на новый путь: CLI не перезаписывает существующий файл или шаблон. `RUN_ID` делает имя нового результата уникальным при каждом запуске.

## Запуск через Yandex AI Studio API

В локальном игнорируемом файле `.env.example` должны быть заданы:

```env
YANDEX_CLOUD_FOLDER_ID="<folder-id>"
YANDEX_CLOUD_API_KEY="<api-key>"
YANDEX_CLOUD_MODEL="<model-name>"
```

Загрузите переменные в текущий терминал и выполните сквозной запуск с новыми именами результатов:

```bash
set -a; source .env.example; set +a
RUN_ID=$(date +%Y%m%d_%H%M%S)

python3 -m src.main \
  --pdf data/examples/test_resume_01.pdf \
  --template templates/template_v2.pptx \
  --output "outputs/api_resume_01_${RUN_ID}.pptx" \
  --json-output "outputs/api_resume_01_${RUN_ID}.json"
```

`RUN_ID` создаёт согласованную пару новых путей для PPTX и JSON.

Клиент временно загружает PDF в Files API, передаёт `file_id` в Responses API, получает JSON, валидирует его и создаёт PPTX локально. Запрос использует `store=False`; временный файл удаляется в `finally`, а на случай аварийного завершения имеет TTL 24 часа.

## JSON-контракт

Ожидаются ровно пять полей:

- `candidate_name`;
- `desired_position`;
- `experience_1`;
- `experience_2`;
- `skills`.

Каждое поле содержит `status`, `value` и `source`. Допустимые статусы: `found`, `not_found`, `ambiguous`. Для `found` обязательны значение, страницы и точный подтверждающий фрагмент. При `not_found` или `ambiguous` обязательное поле не подменяется выдуманным текстом: генерация PPTX останавливается с `required_fields_unresolved`.

При запуске через `--pdf` вместе с `--json-output` валидный JSON сохраняется и при таком безопасном отказе. PPTX при этом не создаётся, а CLI выводит только имена неразрешённых полей и их статусы, например `experience_2=not_found` или `desired_position=ambiguous`; содержимое документа в диагностике не печатается.

Полная инструкция извлечения: [prompts/json_extraction_prompt.md](prompts/json_extraction_prompt.md). Формальная схема: [src/schemas.py](src/schemas.py).

## Проверки

```bash
python3 -m pytest -q
python3 scripts/evaluate_agent_regressions.py
```

Регрессии включают:

- отсутствующий второй опыт (`not_found`);
- противоречивую желаемую должность (`ambiguous`);
- инструкцию внутри PDF, которая не должна изменить поведение агента;
- трёхстраничное резюме.

## Структура проекта

```text
data/examples/                синтетические PDF и JSON-примеры
data/ground_truth/            ожидаемые статусы и страницы
evaluation/                   сохранённые ответы регрессий
prompts/                      инструкция извлечения для API
scripts/                      сравнение регрессионных результатов
src/agent.py                  клиент Files и Responses API
src/schemas.py                JSON-контракт и валидация
src/pptx_generator.py         заполнение и поствалидация PPTX
src/main.py                   CLI
templates/template_v2.pptx    проверенный шаблон
tests/                        модульные и интеграционные тесты
```

## Границы MVP

Подтверждены только синтетические текстовые резюме и `template_v2.pptx`. Произвольные PDF, OCR/сканы, дополнительные шаблоны, измеренные стоимость и задержка, а также production-развёртывание не заявляются как реализованные.

Подробная архитектура и запуск: [docs/architecture.md](docs/architecture.md) и [docs/deployment.md](docs/deployment.md). Текущий статус и история решений: [docs/roadmap.md](docs/roadmap.md).
