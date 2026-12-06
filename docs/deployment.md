# Локальный запуск и конфигурация

## Назначение

Проект запускается локально. Отдельного развёртывания, сервиса, базы данных или облачного хранилища в MVP нет.

## Зависимости

```bash
python3 -m pip install -r requirements.txt
```

`requirements.txt` фиксирует `pydantic`, `pytest`, `python-pptx` и `openai`-совместимый клиент для AI Studio.

## Конфигурация API

Файл `.env.example` локальный и игнорируется Git. В нём должны быть указаны:

```env
YANDEX_CLOUD_FOLDER_ID="<folder-id>"
YANDEX_CLOUD_API_KEY="<api-key>"
YANDEX_CLOUD_MODEL="<model-name>"
```

Загрузите значения только в текущий shell:

```bash
set -a; source .env.example; set +a
```

Не добавляйте файл с фактическими значениями, созданные PPTX, JSON-ответы или временные ссылки в Git.

## Команды

Создание PPTX из существующего JSON:

```bash
RUN_ID=$(date +%Y%m%d_%H%M%S)

python3 -m src.main \
  --input data/examples/extracted_data_test_resume_01.json \
  --template templates/template_v2.pptx \
  --output "outputs/resume_01_${RUN_ID}.pptx"
```

Сквозной запуск через API:

```bash
RUN_ID=$(date +%Y%m%d_%H%M%S)

python3 -m src.main \
  --pdf data/examples/test_resume_01.pdf \
  --template templates/template_v2.pptx \
  --output "outputs/api_resume_01_${RUN_ID}.pptx" \
  --json-output "outputs/api_resume_01_${RUN_ID}.json"
```

Пути `--output` и `--json-output` должны быть новыми. Переменная `RUN_ID` создаёт новые имена; CLI завершится с `output_path_exists`, если файл по указанному пути уже существует.

Если API вернул валидный JSON, но хотя бы одно обязательное поле имеет
`not_found` или `ambiguous`, PPTX не создаётся. При переданном `--json-output`
сохраняется этот JSON для проверки `pages` и `evidence`, а CLI выводит
безопасную причину, например `required_fields_unresolved:
experience_2=not_found`.

## Проверка

```bash
python3 -m pytest -q
python3 scripts/evaluate_agent_regressions.py
```

Последние подтверждённые результаты: `39 passed in 0.21s`, `PASS: 4 agent regression cases` и `OK: outputs/api_resume_01_final.pptx`.

## Ограничения эксплуатации

- использовать только синтетические PDF;
- максимальный размер PDF для локального клиента — 128 МиБ;
- PDF временно загружается в Files API, удаляется в `finally` и получает TTL 24 часа на случай аварийного завершения;
- задержка, стоимость, квоты и production-нагрузка не измерялись;
- OCR, сканы, Object Storage, IAM-настройки и развёртывание сервиса отсутствуют.
