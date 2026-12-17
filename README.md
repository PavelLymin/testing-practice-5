# Subscription Manager API (ПР3, часть 2)

Готовый бэкенд-сервис управления подписками на **FastAPI**: регистрация/авторизация (JWT + bcrypt),
выход из системы (logout с отзывом токена), CRUD подписок с мягким удалением и переводом в паузу,
аналитика расходов за произвольный период с учетом периодичности подписки.

## Структура проекта

```
backend/
├── app/
│   ├── main.py                  # фабрика приложения, роутеры, обработчик ошибок валидации (422 -> 400)
│   ├── dependencies.py          # DI: хранилище, get_current_user (Bearer JWT + blacklist)
│   ├── core/
│   │   ├── config.py            # настройки (SECRET_KEY, срок жизни токена)
│   │   └── security.py          # bcrypt-хеширование, создание/проверка JWT
│   ├── db/
│   │   └── memory.py            # хранилище в памяти (имитация БД, изолированный слой)
│   ├── schemas/
│   │   ├── auth.py              # Pydantic-схемы аутентификации
│   │   └── subscriptions.py     # Pydantic-схемы подписок и аналитики
│   ├── services/                # чистая бизнес-логика (цель QR-02: 100% покрытия)
│   │   ├── auth_service.py
│   │   ├── subscriptions_service.py
│   │   └── analytics_service.py
│   └── routers/                 # тонкий транспортный слой (HTTP)
│       ├── auth.py              # /api/v1/auth: register, login, logout, me
│       ├── subscriptions.py     # /api/v1/subscriptions: CRUD, пауза, мягкое удаление
│       └── analytics.py         # /api/v1/analytics/expenses за период
├── tests/                       # pytest: unit, integration, acceptance и воспроизведения дефектов
├── docs/testing/                # чек-лист, отчет о дефектах и результаты прогонов
├── pytest.ini
└── requirements.txt
```

## Запуск

```bash
# Вариант 1 (рекомендуется) — находясь в папке backend, с активированным venv:
cd "C:\Дз\5 семестр\Тестирование и КК ПО\Практическая 3\backend"
pip install -r requirements.txt
uvicorn app.main:app --reload

# Вариант 2 — из корня практической работы (venv лежит в корне):
venv\Scripts\pip install -r backend\requirements.txt
venv\Scripts\uvicorn app.main:app --reload --app-dir backend
```

Документация Swagger: http://127.0.0.1:8000/docs

## Тесты и покрытие

Лабораторная работа по контролю качества: [план и инструкции](docs/testing/README.md),
[чек-лист из 44 сценариев](docs/testing/checklist.md),
[отчет о дефектах](docs/testing/defect-report.md),
[полный список падающих тестов с причинами](docs/testing/failing-tests.md).

Из каталога `backend` (macOS/Linux):

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pytest -q

# Только приемочные сценарии:
.venv/bin/python -m pytest -m acceptance -q

# Контрольное подмножество без открытых дефектов и покрытие сервисов:
.venv/bin/python -m pytest -m 'not defect' --cov=app.services --cov-branch --cov-fail-under=100
```

В Windows используйте `py` и `.venv\Scripts\python.exe`.
У pytest нет параметра `--app-dir`: запускайте его из `backend`.

Проверка 17.12.2026: **145 passed, 21 failed** (166 тестов, 7 групп дефектов).
Исходные 53 теста проходили; покрытие бизнес-логики и до, и после переработки — 100%
по строкам и ветвям. Полный запуск намеренно показывает открытые дефекты обычными FAIL;
`-m 'not defect'` выбирает только проходящее подмножество и не означает успешную приемку.
Прикладной код не исправлялся. Подробные результаты и версии окружения сохранены в отчете.

## Смоук-тесты (curl)

> **PowerShell 5.x не умеет передавать двойные кавычки в curl.exe** (аргументы `-d '{"..."}'` ломаются).
> Поэтому проще всего запустить готовый скрипт всей цепочки (сервер должен работать в другом терминале):
>
> ```powershell
> powershell -ExecutionPolicy Bypass -File .\smoke.ps1
> ```
>
> Альтернативы: Swagger UI (/docs → Try it out), Git Bash (там curl настоящий), или `Invoke-RestMethod`
> с `-Body '{"email":"ivanov@test.com","password":"password123"}'`.

```bash
# 1. Регистрация (201)
curl -X POST http://127.0.0.1:8000/api/v1/auth/register -H "Content-Type: application/json" -d "{\"email\":\"ivanov@test.com\",\"password\":\"password123\"}"
# 2. Авторизация (200, JWT)
curl -X POST http://127.0.0.1:8000/api/v1/auth/login -H "Content-Type: application/json" -d "{\"email\":\"ivanov@test.com\",\"password\":\"password123\"}"
# 3. Создание подписки (201)
curl -X POST http://127.0.0.1:8000/api/v1/subscriptions -H "Content-Type: application/json" -H "Authorization: Bearer <TOKEN>" -d "{\"title\":\"Spotify\",\"amount\":100.0,\"period\":\"week\",\"start_date\":\"2026-01-01\"}"
# 4. Аналитика за январь (200) — списания активных подписок в диапазоне дат
curl "http://127.0.0.1:8000/api/v1/analytics/expenses?date_from=2026-01-01&date_to=2026-01-31" -H "Authorization: Bearer <TOKEN>"
# 5. Неверный период (400)
curl -X POST http://127.0.0.1:8000/api/v1/subscriptions -H "Content-Type: application/json" -H "Authorization: Bearer <TOKEN>" -d "{\"title\":\"X\",\"amount\":10.0,\"period\":\"day\"}"
# 6. Logout (200) — токен отзывается
curl -X POST http://127.0.0.1:8000/api/v1/auth/logout -H "Authorization: Bearer <TOKEN>"
# 7. Повторное использование отозванного токена (401)
curl http://127.0.0.1:8000/api/v1/auth/me -H "Authorization: Bearer <TOKEN>"
```
