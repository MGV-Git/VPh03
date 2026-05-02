# VPh03 Mini CRM + Google Sheets/Drive

Проект состоит из:
- локального CRM-бэкенда на FastAPI + SQLite;
- десктопного GUI на Tkinter для работы с CRM;
- интеграции с Google Sheets/Google Drive для выгрузки отчетов;
- отдельного генератора случайных отчетов в Google Sheets;
- скрипта массового заполнения CRM тестовыми данными.

Ниже подробно расписано, как это работает, где хранятся данные и откуда брать все нужные значения.

## 1) Архитектура и поток данных

### Основные модули

- `backend/crm.py` — HTTP API (FastAPI) для сущностей: клиенты, сделки, заказы, задачи.
- `backend/crm_db.py` — работа с SQLite: создание таблиц, CRUD, поиск, валидация связей.
- `backend/models.py` — Pydantic-модели запросов/ответов + SQL-схема таблиц.
- `apps/crm_gui.py` — основное desktop-приложение CRM (вкладки Клиенты/Сделки/Заказы/Задачи).
- `apps/report_tk_app.py` — отдельный генератор случайных отчетов в Google Sheets.
- `modules/sheet_module.py` — клиент Google Sheets API.
- `modules/drive_module.py` — клиент Google Drive API.
- `seed_random_crm_demo.py` — наполнение CRM случайными данными через HTTP API.

### Как идут данные

1. Пользователь работает в GUI (`apps/crm_gui.py`).
2. GUI отправляет REST-запросы в API (`backend/crm.py`) на `CRM_API_BASE` (обычно `http://127.0.0.1:8000`).
3. API вызывает `CRMDatabase` (`backend/crm_db.py`) и сохраняет/читает данные из SQLite.
4. База данных хранится в файле `data/crm.sqlite3` (по умолчанию).
5. При нажатии «Выгрузить отчёт» в GUI:
   - создаётся новая Google Таблица в нужной папке Google Drive;
   - текущие строки из вкладки GUI выгружаются в эту таблицу;
   - применяется авто-оформление.

Отдельно:
- `apps/report_tk_app.py` генерирует случайные строки и пишет их в уже существующую таблицу Google Sheets (по `GOOGLE_SHEETS_SPREADSHEET_ID`).
- `seed_random_crm_demo.py` создаёт много клиентов/сделок/заказов/задач в CRM API для демонстрации.

---

## 2) Где лежат данные и конфиги

### Локальные данные CRM

- Основное хранилище CRM: `data/crm.sqlite3`.
- Если файл отсутствует, он создаётся автоматически при старте API.
- Путь берётся из:
  - переменной `CRM_DB_PATH`, либо
  - дефолта: `<корень проекта>/data/crm.sqlite3`.

### Конфиг окружения

- Файл: `.env` в корне проекта.
- В нем задаются параметры Google и (опционально) БД/API.

### Локальные OAuth/credentials-файлы

- `credentials/client_secret_....json` — OAuth client secret (из Google Cloud Console).
- `credentials/vph02-....json` — ключ service account (если используете service account режим).
- `google_oauth_token_crm_gui.json` или `credentials/google_oauth_token.json` — пользовательский OAuth токен (создается после первого входа в Google через OAuth flow).
- `crm_google_gui_settings.json` — настройки кнопки `Google...` из GUI:
  - путь к OAuth client secret,
  - путь к OAuth token,
  - ID папки Drive для выгрузки.

---

## 3) Откуда брать данные (самое важное)

Ниже пошагово, где получить каждый ID/файл.

### 3.1 `GOOGLE_SHEETS_SPREADSHEET_ID`

Нужен для `apps/report_tk_app.py` (генератор отчетов в существующую таблицу).

Где взять:
1. Откройте нужную Google Таблицу в браузере.
2. В URL будет вид:
   - `https://docs.google.com/spreadsheets/d/<SPREADSHEET_ID>/edit...`
3. Скопируйте часть между `/d/` и `/edit`.
4. Запишите в `.env`:
   - `GOOGLE_SHEETS_SPREADSHEET_ID=<ваш_ID>`.

### 3.2 `GOOGLE_DRIVE_FOLDER_ID`

Нужен для `apps/crm_gui.py`, когда выгружаете отчёт кнопкой «Выгрузить отчёт» (через окно `Google...`).

Где взять:
1. Откройте нужную папку в Google Drive.
2. URL вида:
   - `https://drive.google.com/drive/folders/<FOLDER_ID>`
3. Скопируйте `<FOLDER_ID>`.
4. Вставьте в поле «ID папки Drive» в диалоге `Google...` внутри CRM GUI.

### 3.3 OAuth client secret JSON

Нужен для режима `oauth_user` (в проекте этот режим используется в GUI выгрузке и может быть включен в `.env`).

Где взять:
1. Google Cloud Console -> ваш проект.
2. Включите API:
   - Google Drive API,
   - Google Sheets API.
3. OAuth consent screen -> настройте приложение.
4. Credentials -> Create Credentials -> OAuth client ID.
5. Тип: Desktop app.
6. Скачайте JSON.
7. Положите файл в `credentials/` и укажите путь:
   - либо в `crm_google_gui_settings.json`,
   - либо в `.env` через `GOOGLE_OAUTH_CLIENT_SECRET_FILE`.

### 3.4 OAuth token JSON

Где взять:
- вручную получать не нужно;
- создается автоматически после первого успешного OAuth-входа (браузер откроется сам).

Что важно:
- это чувствительный файл;
- хранить локально, не публиковать в git;
- при компрометации токен нужно отозвать в Google Account Security.

### 3.5 Service account JSON (если нужен режим service_account)

Где взять:
1. Google Cloud Console -> IAM & Admin -> Service Accounts.
2. Create service account.
3. Keys -> Add key -> JSON.
4. Сохраните JSON в `credentials/`.
5. В `.env`:
   - `GOOGLE_SERVICE_ACCOUNT_FILE=<путь_к_json>`.
6. Обязательно предоставьте этому service account доступ к нужной таблице/папке (Share по email service account).

---

## 4) Структура данных CRM (SQLite)

Таблицы (создаются автоматически):
- `clients`:
  - `id`, `full_name`, `email`, `phone`, `status(active|archived)`, `notes`, `created_at`, `updated_at`.
- `deals`:
  - `id`, `title`, `description`, `amount`, `status(new|in_progress|won|lost|on_hold)`, `client_id`, timestamps.
- `orders`:
  - `id`, `order_number(UNIQUE)`, `total_amount`, `status(new|processing|completed|cancelled)`, `client_id`, `deal_id`, `notes`, timestamps.
- `tasks`:
  - `id`, `title`, `description`, `due_date`, `is_done(0|1)`, `priority(low|normal|high)`, `client_id`, `deal_id`, timestamps.

Связи:
- `deals.client_id -> clients.id`.
- `orders.client_id -> clients.id`.
- `orders.deal_id -> deals.id`.
- `tasks.client_id -> clients.id`.
- `tasks.deal_id -> deals.id`.

---

## 5) API: как использовать

### Базовый URL

- По умолчанию: `http://127.0.0.1:8000`.

### Health

- `GET /` -> проверка, что это Mini CRM API.

### Clients

- `POST /clients`
- `GET /clients?include_archived=false|true`
- `GET /clients/search?q=...&include_archived=true|false`
- `GET /clients/{client_id}`
- `PATCH /clients/{client_id}`
- `PATCH /clients/{client_id}/archive`
- `DELETE /clients/{client_id}`

### Deals

- `POST /deals`
- `GET /deals`
- `GET /deals/search?q=...`
- `GET /deals/{deal_id}`
- `PATCH /deals/{deal_id}`
- `PATCH /deals/{deal_id}/link-client`
- `DELETE /deals/{deal_id}`

### Orders

- `POST /orders`
- `GET /orders`
- `GET /orders/search?q=...`
- `GET /orders/{order_id}`
- `PATCH /orders/{order_id}`
- `DELETE /orders/{order_id}`

### Tasks

- `POST /tasks`
- `GET /tasks?done_only=true|false`
- `GET /tasks/search?q=...`
- `GET /tasks/{task_id}`
- `PATCH /tasks/{task_id}`
- `PATCH /tasks/{task_id}/done`
- `DELETE /tasks/{task_id}`

---

## 6) Запуск проекта (локально)

## 6.1 Установка зависимостей

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## 6.2 Запуск API

Из папки `backend`:

```powershell
cd backend
..\venv\Scripts\python.exe crm.py
```

API поднимется на `http://127.0.0.1:8000`.

## 6.3 Запуск CRM GUI

Из корня проекта:

```powershell
.\venv\Scripts\python.exe apps\crm_gui.py
```

В GUI:
- убедитесь, что `API` указывает на живой backend;
- работайте с вкладками Клиенты/Сделки/Заказы/Задачи;
- для выгрузки в Google нажмите `Google...`, заполните пути и папку.

## 6.4 Генерация тестовых данных в CRM

После старта API:

```powershell
.\venv\Scripts\python.exe seed_random_crm_demo.py
```

Можно управлять:
- `CRM_API_BASE` (куда отправлять данные),
- `CRM_SEED_COUNT` (сколько записей на сущность).

## 6.5 Генератор случайных отчетов в Google Sheets

```powershell
.\venv\Scripts\python.exe apps\report_tk_app.py
```

Требует в `.env`:
- `GOOGLE_SHEETS_SPREADSHEET_ID`,
- корректные Google credentials (service account или OAuth, в зависимости от режима).

---

## 7) Запуск через Docker

```powershell
docker compose up --build
```

Что происходит:
- контейнер поднимает API на `8000`;
- код `backend` и папка `data` монтируются как volume;
- БД будет храниться в `./data/crm.sqlite3` на хосте;
- используется `watchmedo` для автоперезапуска при изменении Python-файлов.

---

## 8) Как работает выгрузка отчета из CRM GUI в Google

По кнопке «Выгрузить отчёт» на любой вкладке:
1. Берутся текущие строки из `Treeview` на вкладке.
2. Формируется матрица:
   - заголовок отчета;
   - метаданные (время формирования);
   - таблица данных;
   - блок «Анализ» (кол-во строк, сумма/среднее/min/max для числовых колонок).
3. Через `GoogleDriveClient` создается новая Google Таблица в указанной папке.
4. Через `GoogleSheetClient` данные записываются в `A1`.
5. Применяется стиль (merge, цвета, banding, границы, frozen rows).
6. GUI показывает ссылку на созданный файл.

---

## 9) Важные замечания по безопасности

- В проекте есть чувствительные файлы (`.env`, OAuth токены, client secret, service account key).
- Не коммитьте их в публичные репозитории.
- Рекомендуется:
  - хранить секреты вне репозитория (или в менеджере секретов);
  - использовать отдельные тестовые Google-проекты/аккаунты;
  - при утечке немедленно отозвать токены и перевыпустить ключи.

---

## 10) Частые проблемы

- `HTTP 400 / ValueError Client with id=... does not exist`:
  - в сделке/заказе/задаче указан несуществующий `client_id`.
- `HTTP 400 UNIQUE constraint failed: orders.order_number`:
  - номер заказа уже существует.
- `OAuth client-secret JSON не найден`:
  - неверный путь в `Google...` или `.env`.
- `Drive не вернул ID созданной таблицы`:
  - проверьте права доступа и корректность OAuth/Drive scope.
- GUI не подключается к API:
  - убедитесь, что backend запущен и `CRM_API_BASE`/поле `API` в GUI корректны.

---

Если нужно, следующим шагом могу добавить в README отдельный раздел с примерами JSON-запросов к каждому endpoint (готовые `curl`/PowerShell-команды для копипаста).
