# Log Analyzer — Агрегатор логов Apache

FastAPI (Python) + PostgreSQL + Vanilla JS frontend.

## Быстрый старт

### 1. PostgreSQL
```bash
# Создать БД
psql -U postgres -c "CREATE DATABASE apache_logs;"
```

### 2. Backend
```bash
cd backend
pip install -r requirements.txt

# Создать пользователя (по умолчанию admin / admin123)
python create_admin.py

# Запустить сервер
python main.py
```

Сервер стартует на http://localhost:8000

### 3. Логи
Положите `.log`-файлы Apache в папку `logs/` (или измените путь в `config.json`).

---

## Конфигурация (`backend/config.json`)

| Поле | Описание |
|------|----------|
| `database_url` | Строка подключения SQLAlchemy |
| `secret_key` | Секрет для JWT (**обязательно смените в продакшене**) |
| `logs.directory` | Папка с лог-файлами |
| `logs.file_mask` | Маска файлов (`*.log`) |
| `cron.enabled` | Включить автоматический парсинг |
| `cron.interval_minutes` | Интервал авто-парсинга |

---

## API

| Метод | URL | Описание |
|-------|-----|----------|
| `POST` | `/token` | Авторизация → JWT |
| `POST` | `/api/parse` | Принудительный парсинг логов |
| `GET`  | `/api/status` | Статус планировщика |
| `GET`  | `/api/logs` | Список записей с фильтрами |
| `GET`  | `/api/logs/group-by-ip` | Агрегация по IP |
| `GET`  | `/api/logs/group-by-date` | Агрегация по дате |
| `GET`  | `/api/logs/urls` | Список URL с количеством обращений |
| `GET`  | `/api/logs/{id}` | Детали одной записи |

### Параметры фильтрации (`/api/logs`)
- `ip` — фильтр по IP-адресу
- `date_from`, `date_to` — диапазон дат (ISO 8601: `2024-10-10T00:00:00`)
- `keyword` — поиск по URL, IP, User-Agent
- `status_code` — HTTP статус
- `url` — точный URL
- `page`, `page_size` — пагинация

### Авторизация
Все `/api/*` эндпоинты требуют заголовок:
```
Authorization: Bearer <token>
```

---

## Структура проекта
```
log_analyzer_project/
├── backend/
│   ├── main.py          # FastAPI приложение
│   ├── models.py        # SQLAlchemy модели (User, LogEntry)
│   ├── database.py      # Подключение к БД
│   ├── auth.py          # JWT авторизация
│   ├── parser.py        # Парсер Apache Combined Log Format
│   ├── create_admin.py  # Создание пользователя
│   ├── config.json      # Конфигурация
│   └── requirements.txt
├── frontend/
│   ├── index.html       # SPA интерфейс
│   └── app.js           # AJAX логика (Fetch API)
├── logs/
│   └── access.log       # Лог-файлы Apache (сюда класть логи)
└── README.md
```
