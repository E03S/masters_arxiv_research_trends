# arXiv Research API

ДЗ-4 (BASE) для ВКР «Раннее обнаружение перспективных научных направлений по текстам публикаций arXiv: тематическое моделирование, прогнозирование и устойчивость к дрейфу».

Сервис анализирует публикации и граф цитирований, сохраняет параметры анализа и результаты в PostgreSQL. Результаты других исследовательских экспериментов можно импортировать из ноутбуков. Обучение моделей через API пока не реализовано.

## Запуск

Нужен Docker с Compose v2. Команды для Bash/WSL:

```bash
cp .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"
```

В `.env` задайте `JWT_SECRET` (сгенерированный ключ), `APP_USERNAME`, `APP_PASSWORD` и пароль PostgreSQL. Пароль в `DATABASE_URL` должен совпадать с `POSTGRES_PASSWORD` (используйте URL-безопасные символы). Не добавляйте `.env` в Git.

```bash
docker compose up --build -d
docker compose ps
docker compose logs api
```

Swagger: http://localhost:8000/docs

Миграции выполняются при запуске API. Вручную применить миграции и создать начальную запись:

```bash
docker compose exec api alembic upgrade head
docker compose exec api python -m scripts.seed
```

PostgreSQL хранит данные в томе `pgdata`. Команда `docker compose down` его сохраняет, `docker compose down -v` удаляет.

## Датасет

По умолчанию используется небольшой синтетический датасет `demo_data/`. Его метрики не являются результатами ВКР.

Для реального анализа положите `papers_meta.csv` и `edges.csv` в `data/`, установите в `.env` `DATA_DIR=/data`, `DATASET_VERSION=arxiv-v1` (или другую версию ваших данных) и перезапустите API:

```bash
docker compose up -d --force-recreate api
```

Если данные ещё не собраны, можно воспользоваться исходными скриптами:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python arxiv_pipeline.py metadata --categories cs.CV cs.LG cs.CL --start-year 2018 --end-year 2023 --per-month 300 --out data/papers.jsonl
python arxiv_pipeline.py citations --papers data/papers.jsonl --out-dir data
python dataset_report.py --data-dir data --out data/dataset_report.txt
```

При необходимости расширения выборки запустите `arxiv_pipeline.py snowball --papers data/papers.jsonl --out-dir data` и повторно выполните `citations`. API не выполняет сетевой сбор. Веса моделей для текущего сценария не нужны.

## API

| Метод | Путь | Назначение |
|---|---|---|
| GET | `/info` | Описание сервиса |
| POST | `/experiments` | Анализ датасета |
| GET | `/experiments` | История, фильтры и пагинация |
| GET | `/experiments/{id}` | Результат эксперимента |
| POST | `/auth/login` | Получение JWT |
| DELETE | `/experiments/{id}` | Удаление по JWT |
| POST | `/experiments/results` | Импорт внешних результатов по JWT |

Пример основного сценария:

```bash
curl http://localhost:8000/info
curl -i -X POST http://localhost:8000/experiments \
  -H 'Content-Type: application/json' \
  -d '{"name":"CV analysis","category":"cs.CV","source":"core","start_year":2018,"end_year":2023}'
```

`GET /info` возвращает 200 и имя `arXiv Research API`. POST возвращает 201 и запись с `status: completed`. Для демоданных ожидаются метрики `papers: 2`, `citation_edges: 1`, `mean_citations: 7.0`, `largest_weak_component: 2`.

## Устройство приложения

В `app/routers` находятся маршруты, в `app/schemas` — схемы Pydantic v2, в `app/services` — расчёт метрик, в `app/models` и `app/repositories` — ORM и запросы к базе.

При POST `/experiments` FastAPI валидирует `ExperimentCreate` и передаёт сессию БД и настройки через `Depends`. Сервис читает CSV, фильтрует статьи, оставляет рёбра между выбранными статьями и рассчитывает метрики (в том числе через `components` из `dataset_report.py`). Репозиторий сохраняет результат и возвращает запись. DELETE и импорт дополнительно используют `Depends(current_user)` для проверки JWT.

Для будущих этапов предусмотрены типы `classification`, `topic_modeling`, `emergence_detection`, `forecasting`, `drift_analysis`. Импорт принимает конфигурацию и фактически рассчитанные метрики, но не запускает обучение.

Ограничения анализа: `core` — основной сбор с лимитом на категорию и месяц, `snowball` — дополнительно выбранные цитируемые работы. Метрики описывают выборку, не весь arXiv. Суммарные цитирования не являются историческими значениями. Пропущенные citation_count исключаются из среднего.

## Проверки

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

Тесты используют отдельные временные CSV и SQLite. Они проверяют API, JWT, валидацию, фильтры, пагинацию, сохранение, удаление и миграции.

Для проверки пагинации создайте четыре записи с категорией `cs.CV`:

```bash
curl 'http://localhost:8000/experiments?category=cs.CV&limit=2&offset=0'
curl 'http://localhost:8000/experiments?category=cs.CV&limit=2&offset=2'
```

Страницы не должны пересекаться. Сортировка по ID, фильтр применяется до пагинации. Несуществующая категория возвращает `[]`, отрицательный offset и неположительный limit — 422. Также доступны фильтры `model`, `status`, `experiment_type`.

Проверка JWT (замените ID и данные входа своими):

```bash
curl -i -X DELETE http://localhost:8000/experiments/1
curl http://localhost:8000/experiments/1
curl -X POST http://localhost:8000/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"researcher","password":"YOUR_PASSWORD"}'
```

Без токена DELETE возвращает 401, запись остаётся. Скопируйте `access_token` в локальную переменную `TOKEN`. JWT содержит `sub`, `iat`, `exp`; проверяются подпись, срок действия и пользователь.

```bash
curl -i -X DELETE http://localhost:8000/experiments/1 -H "Authorization: Bearer $TOKEN"
docker compose down
docker compose up -d
# После готовности API:
curl -i http://localhost:8000/experiments/1
```

Успешное удаление даёт 204, чтение после перезапуска — 404.

Проверка контейнеров:

```bash
docker compose build
docker compose exec api id
docker compose exec api alembic current
python scripts/smoke_docker.py
```

`id` должен показать пользователя `app`, не root. Smoke-test проверяет PostgreSQL, JWT, пагинацию и сохранение данных при двух перезапусках Compose без удаления тома. Запускайте только в локальном окружении. При прерывании проверки могут остаться тестовые записи.

Интеграционная проверка на демоданных прошла в отдельном проекте Docker Compose с PostgreSQL 16.15. Alembic применил миграции до `0002 (head)`. После первого пересоздания контейнеров API вернул сохранённый эксперимент без изменений. После удаления эксперимента и повторного пересоздания контейнеров API вернул 404.
