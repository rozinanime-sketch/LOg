# Log Analyzer — Агрегатор логов Apache

Приложение для парсинга, хранения и анализа access-логов веб-сервера Apache.

**Стек:** Python 3.10+, FastAPI, SQLAlchemy, PostgreSQL, Vanilla JS (Fetch API)

---

## Быстрый старт

### 1. Клонировать репозиторий
```bash
git clone <url>
cd log_analyzer_project
```

### 2. PostgreSQL — создать базу данных
```bash
psql -U postgres -c "CREATE DATABASE apache_logs;"
```

### 3. Виртуальное окружение и зависимости
```bash
cd backend
python -m venv .venv
source .venv/bin/activate      # Linux / macOS
# .venv\Scripts\activate       # Windows

pip install -r requirements.txt
```

### 4. Конфигурация
Отредактируйте `backend/config.json`:
```json
{
  "database_url": "postgresql://postgres:ВАШ_ПАРОЛЬ@localhost:5432/apache_logs",
  "secret_key": "ПРИДУМАЙТЕ_СЕКРЕТ",
  "logs": {
    "directory": "/абсолютный/путь/до/папки/logs",
    "file_mask": "*.log",
    "encoding": "utf-8"
  },
  "cron": {
    "enabled": true,
    "interval_minutes": 60
  },
  "server": {
    "host": "0.0.0.0",
    "port": 8000
  }
}
```

### 5. Создать пользователя-администратора
```bash
# По умолчанию: admin / admin123
python create_admin.py

# Или с указанием логина и пароля:
python create_admin.py myuser mypassword
```

### 6. Положить лог-файлы Apache
Скопируйте `.log`-файлы в папку `logs/` (или укажите другой путь в `config.json`).

Поддерживается **Apache Combined Log Format**:
```
192.168.1.1 - frank [10/Oct/2024:13:55:36 -0700] "GET /index.html HTTP/1.1" 200 2326 "http://example.com/" "Mozilla/5.0"
```

### 7. Запуск

#### Веб-интерфейс (браузер)
```bash
python main.py
```
Открыть: **http://localhost:8000**
Войти: `admin` / `admin123`

#### Консольный интерфейс (CLI)
```bash
python cli.py
```

---

## Веб-интерфейс

| Вкладка | Описание |
|---------|----------|
| **Записи** | Таблица логов с фильтрами по IP, датам, ключевому слову, статус-коду. Клик по строке — детальная карточка |
| **По IP** | Агрегация: количество запросов и суммарный трафик по каждому IP |
| **По дате** | Количество запросов и трафик по каждому дню |
| **URL** | Список уникальных URL с количеством обращений. Клик — записи по выбранному URL |
| **Парсинг** | Принудительный запуск парсинга, статус cron-планировщика, результаты |

---

## Консольный интерфейс (CLI)

```bash
cd backend
python cli.py
```

Меню:
```
[1] Список записей        — фильтры по IP, датам, ключевому слову, статусу
[2] Группировка по IP     — запросов, трафик, первый/последний визит
[3] Группировка по дате   — запросов и трафик по дням
[4] Список URL            — топ URL, выбор для просмотра записей
[5] Детали записи по ID   — полная карточка + сырая строка лога
[6] Запустить парсинг     — импорт новых строк из лог-файлов
[0] Выход
```

Все пункты поддерживают фильтрацию по IP, диапазону дат, ключевому слову и статус-коду.

---

## API

Все эндпоинты (кроме `/token`) требуют заголовок:
```
Authorization: Bearer <token>
```

### Авторизация
```http
POST /token
Content-Type: application/x-www-form-urlencoded

username=admin&password=admin123
```
Ответ: `{"access_token": "...", "token_type": "bearer"}`

### Эндпоинты

| Метод | URL | Описание |
|-------|-----|----------|
| `POST` | `/token` | Авторизация → JWT-токен |
| `POST` | `/api/parse` | Принудительный запуск парсинга |
| `GET`  | `/api/status` | Статус планировщика и последнего парсинга |
| `GET`  | `/api/logs` | Список записей с фильтрами и пагинацией |
| `GET`  | `/api/logs/group-by-ip` | Агрегация по IP |
| `GET`  | `/api/logs/group-by-date` | Агрегация по дате |
| `GET`  | `/api/logs/urls` | Список URL с количеством обращений |
| `GET`  | `/api/logs/{id}` | Детали одной записи |

### Параметры фильтрации (`/api/logs`, `/api/logs/group-by-ip` и др.)

| Параметр | Тип | Описание |
|----------|-----|----------|
| `ip` | string | Фильтр по IP-адресу |
| `date_from` | string | Начало диапазона (ISO 8601: `2024-10-10T00:00:00`) |
| `date_to` | string | Конец диапазона (ISO 8601) |
| `keyword` | string | Поиск по URL, IP, User-Agent |
| `status_code` | int | HTTP статус-код (200, 404, 500…) |
| `url` | string | Точный URL |
| `page` | int | Номер страницы (по умолчанию 1) |
| `page_size` | int | Записей на странице (по умолчанию 50, макс 500) |

### Пример запроса
```bash
# Получить токен
TOKEN=$(curl -s -X POST http://localhost:8000/token \
  -d "username=admin&password=admin123" | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")

# Запросы с 192.168.1.1 за октябрь 2024, статус 200
curl -H "Authorization: Bearer $TOKEN" \
  "http://localhost:8000/api/logs?ip=192.168.1.1&date_from=2024-10-01&date_to=2024-10-31&status_code=200"

# Группировка по IP
curl -H "Authorization: Bearer $TOKEN" \
  "http://localhost:8000/api/logs/group-by-ip"

# Принудительный парсинг
curl -X POST -H "Authorization: Bearer $TOKEN" \
  "http://localhost:8000/api/parse"
```

---

## Структура проекта

```
log_analyzer_project/
├── backend/
│   ├── main.py          # FastAPI: эндпоинты, cron-планировщик (APScheduler)
│   ├── cli.py           # Консольный интерфейс (CLI)
│   ├── models.py        # SQLAlchemy модели: User, LogEntry
│   ├── database.py      # Подключение к БД, сессии
│   ├── auth.py          # JWT авторизация (PyJWT + bcrypt)
│   ├── parser.py        # Парсер Apache Combined Log Format (regex)
│   ├── create_admin.py  # Создание пользователя
│   ├── config.json      # Конфигурация приложения
│   └── requirements.txt
├── frontend/
│   ├── index.html       # SPA: разметка и стили
│   └── app.js           # Вся логика: Fetch API, фильтры, прогресс-бар
├── logs/
│   └── access.log       # Сюда кладутся лог-файлы Apache
└── README.md
```

---

## Автоматический парсинг (Cron)

Планировщик запускается автоматически при старте сервера.  
Интервал задаётся в `config.json` → `cron.interval_minutes`.  
Для отключения: `"enabled": false`.

---

## Требования

- Python 3.10+
- PostgreSQL 13+
- Современный браузер (Chrome, Firefox, Edge)
