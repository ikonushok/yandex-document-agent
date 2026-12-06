# Yandex Document Agent

Учебный гибридный MVP для сценария «PDF резюме → проверяемый JSON → редактируемый PPTX». Агент Yandex AI Studio извлекает факты и их источники; локальный детерминированный Python-модуль проверяет JSON и заполняет утверждённый шаблон презентации.

## Подтверждённый сценарий

На синтетических одно- и двухстраничных резюме подтверждены:

- агент возвращает пять полей JSON: ФИО, желаемую должность, два опыта или проекта и навыки;
- для найденных значений указаны страницы и дословные фрагменты источника;
- `not_found` возвращается без придуманного значения;
- JSON проходит локальную Pydantic-валидацию;
- модуль заполняет `templates/template_v2.pptx`, повторно открывает результат и проверяет подстановки;
- владелец проекта вручную проверил два созданных PPTX: они редактируемы, соответствуют JSON и не переполнены.

Проверены только синтетические резюме и один текущий шаблон. OCR, сканы и произвольные PDF не реализованы. Сквозной вызов локального клиента AI Studio проверен на шести синтетических PDF: для четырёх полных сценариев созданы валидированный JSON и редактируемый PPTX; для отсутствующего и неоднозначного обязательного поля CLI корректно завершилась с `required_fields_unresolved` до изменения PPTX.

Последняя локальная проверка: 39 тестов пройдено. Дополнительно в Agent Atelier пройдены четыре синтетические регрессии: not_found, ambiguous, prompt injection и трёхстраничный PDF.

## Архитектура

```text
PDF → Yandex AI Studio Agent → JSON → Pydantic → python-pptx → PPTX
```

Модель отвечает только за семантическое извлечение и смысловое сокращение. Режим `--input` не вызывает модель и не требует ключа; режим `--pdf` вызывает AI Studio из локального кода и требует ключ.

## Локальный запуск

Установите зависимости:

```bash
python3 -m pip install -r requirements.txt
```

Создайте PPTX из JSON агента:

```bash
python3 -m src.main \
  --input data/examples/extracted_data_test_resume_01.json \
  --template templates/template_v2.pptx \
  --output outputs/resume_01.pptx
```

Команда валидирует JSON, проверяет 11 плейсхолдеров шаблона, сохраняет новый файл и повторно его открывает. Путь `--output` должен быть новым: существующий файл команда не перезаписывает.

Запуск тестов:

```bash
python3 -m pytest -q
```

## Программный запуск через AI Studio

Этот режим временно загружает PDF в Files API, передаёт его `file_id` в Responses API, получает JSON, валидирует его и создаёт PPTX локально. Для проверки используйте только синтетический PDF.

Добавьте в локальный игнорируемый файл ещё одну переменную с именем модели,
выбранной в AI Studio:

```env
YANDEX_CLOUD_MODEL="<имя_модели>"
```

Установите зависимость, загрузите локальные переменные в текущий терминал и
запустите сценарий:

```bash
python3 -m pip install -r requirements.txt
set -a; source .env.example; set +a
python3 -m src.main \
  --pdf data/examples/test_resume_01.pdf \
  --template templates/template_v2.pptx \
  --output outputs/api_resume_01.pptx \
  --json-output outputs/api_resume_01.json
```

Клиент не печатает ключ, загружает PDF из памяти, устанавливает `store=False` и удаляет файл после запроса. Если процесс аварийно завершится до удаления, для файла задано истечение через 24 часа. Ограничение локального клиента — PDF до 128 МиБ. Успешно проверены `test_resume_01.pdf`, `test_resume_02.pdf`, `test_resume_05_prompt_injection.pdf` и `test_resume_06_long.pdf`; для `test_resume_03_not_found.pdf` и `test_resume_04_ambiguous.pdf` подтверждён защитный отказ `required_fields_unresolved`. Задержка и стоимость не измерены.

## JSON-контракт

Ожидаются только поля `candidate_name`, `desired_position`, `experience_1`, `experience_2`, `skills`. У каждого поля есть `status`, `value` и `source`.

- `found` — непустые `value`, `source.pages` и `source.evidence`;
- `not_found` — строго `value: null` и `source: null`;
- `ambiguous` — непустые `value` и `source`, но генератор останавливается до изменения PPTX;
- описания опыта имеют жёсткий предел 300 символов;
- заголовок `Резюме` задаётся локально, агент его не передаёт.

Полный промпт: [prompts/json_extraction_prompt.md](prompts/json_extraction_prompt.md). Формальная схема: [src/schemas.py](src/schemas.py).

## Структура

```text
data/examples/       синтетические PDF и JSON-примеры
prompts/             инструкция извлечения и эталонный экспериментальный промпт
src/schemas.py       JSON-контракт
src/pptx_generator.py
                     детерминированное заполнение и поствалидация PPTX
src/main.py          локальная CLI-точка входа
templates/           утверждённый шаблон
tests/               тесты схемы, генератора и CLI
```

Подробный статус, ограничения и следующий этап — в [docs/roadmap.md](docs/roadmap.md).

Пакет синтетических регрессий и порядок его прогона: [docs/agent_regression_protocol.md](docs/agent_regression_protocol.md).
