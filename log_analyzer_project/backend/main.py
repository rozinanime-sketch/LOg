"""
Log Analyzer — FastAPI backend
Эндпоинты:
  POST /token                   — авторизация, получение JWT
  GET  /api/logs                — список записей (фильтры: ip, date_from, date_to, keyword, status_code, url)
  GET  /api/logs/group-by-ip    — агрегация по IP
  GET  /api/logs/group-by-date  — агрегация по дате
  GET  /api/logs/urls           — список уникальных URL с количеством обращений
  GET  /api/logs/{id}           — детальная карточка записи
  POST /api/parse               — принудительный запуск парсинга (требует токен)
  GET  /api/status              — состояние планировщика и последнего парсинга
"""
import json
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Optional

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, cast, Date
from sqlalchemy.orm import Session

from auth import create_access_token, get_current_user, verify_password
from database import SessionLocal, get_db
from models import LogEntry, User, init_db
from parser import parse_all

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("log_analyzer")

# ── Конфиг ────────────────────────────────────────────────────────────────────
_CFG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
with open(_CFG_PATH, encoding="utf-8") as _f:
    _cfg = json.load(_f)

CRON_ENABLED  = _cfg.get("cron", {}).get("enabled", True)
CRON_INTERVAL = _cfg.get("cron", {}).get("interval_minutes", 60)

# ── Планировщик ───────────────────────────────────────────────────────────────
scheduler = BackgroundScheduler()
_last_parse_result: list = []
_last_parse_time:   Optional[str] = None


def _scheduled_parse():
    global _last_parse_result, _last_parse_time
    logger.info("Cron: запуск планового парсинга")
    db = SessionLocal()
    try:
        _last_parse_result = parse_all(db)
        _last_parse_time   = datetime.utcnow().isoformat()
    except Exception as exc:
        logger.error("Ошибка планового парсинга: %s", exc)
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    if CRON_ENABLED:
        scheduler.add_job(_scheduled_parse, "interval", minutes=CRON_INTERVAL,
                          id="log_parse", replace_existing=True)
        scheduler.start()
        logger.info("Планировщик запущен, интервал=%d мин", CRON_INTERVAL)
    yield
    if scheduler.running:
        scheduler.shutdown(wait=False)


# ── Приложение ────────────────────────────────────────────────────────────────
app = FastAPI(title="Log Analyzer API", version="1.0.0", lifespan=lifespan)

app.add_middleware(CORSMiddleware, allow_origins=["*"],
                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


# ── Авторизация ───────────────────────────────────────────────────────────────
@app.post("/token", tags=["auth"])
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == form_data.username).first()
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Неверное имя пользователя или пароль",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = create_access_token({"sub": user.username})
    return {"access_token": token, "token_type": "bearer", "username": user.username}


# ── Парсинг ───────────────────────────────────────────────────────────────────
@app.post("/api/parse", tags=["parser"])
def force_parse(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Принудительно запустить парсинг лог-файлов."""
    global _last_parse_result, _last_parse_time
    try:
        result = parse_all(db)
        _last_parse_result = result
        _last_parse_time   = datetime.utcnow().isoformat()
        return {"status": "ok", "parsed_at": _last_parse_time, "results": result}
    except Exception as exc:
        logger.error("Ошибка принудительного парсинга: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/status", tags=["parser"])
def get_status(current_user: User = Depends(get_current_user)):
    return {
        "cron_enabled":      CRON_ENABLED,
        "cron_interval_min": CRON_INTERVAL,
        "last_parse":        _last_parse_time,
        "last_results":      _last_parse_result,
        "scheduler_running": scheduler.running if CRON_ENABLED else False,
    }


# ── Общие фильтры ─────────────────────────────────────────────────────────────
def _apply_filters(q, ip, date_from, date_to, keyword, status_code, url):
    if ip:
        q = q.filter(LogEntry.ip_address == ip)
    if date_from:
        try:
            q = q.filter(LogEntry.timestamp >= datetime.fromisoformat(date_from))
        except ValueError:
            raise HTTPException(400, f"Неверный date_from: {date_from}. Используйте ISO 8601.")
    if date_to:
        try:
            q = q.filter(LogEntry.timestamp <= datetime.fromisoformat(date_to))
        except ValueError:
            raise HTTPException(400, f"Неверный date_to: {date_to}. Используйте ISO 8601.")
    if status_code:
        q = q.filter(LogEntry.status_code == status_code)
    if keyword:
        kw = f"%{keyword}%"
        q = q.filter(LogEntry.url.ilike(kw) | LogEntry.ip_address.ilike(kw) | LogEntry.user_agent.ilike(kw))
    if url:
        q = q.filter(LogEntry.url == url)
    return q


# ── Логи: список ─────────────────────────────────────────────────────────────
@app.get("/api/logs", tags=["logs"])
def list_logs(
    ip:          Optional[str] = Query(None, description="Фильтр по IP-адресу"),
    date_from:   Optional[str] = Query(None, description="Начало диапазона (ISO 8601)"),
    date_to:     Optional[str] = Query(None, description="Конец диапазона (ISO 8601)"),
    keyword:     Optional[str] = Query(None, description="Ключевое слово (URL / IP / агент)"),
    status_code: Optional[int] = Query(None, description="HTTP статус-код"),
    url:         Optional[str] = Query(None, description="Точный URL"),
    page:        int           = Query(1,  ge=1),
    page_size:   int           = Query(50, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(LogEntry)
    q = _apply_filters(q, ip, date_from, date_to, keyword, status_code, url)
    total = q.count()
    items = q.order_by(LogEntry.timestamp.desc()).offset((page - 1) * page_size).limit(page_size).all()

    return {
        "total":     total,
        "page":      page,
        "page_size": page_size,
        "pages":     max(1, (total + page_size - 1) // page_size),
        "items": [
            {
                "id":            e.id,
                "ip_address":    e.ip_address,
                "timestamp":     e.timestamp.isoformat() if e.timestamp else None,
                "method":        e.method,
                "url":           e.url,
                "status_code":   e.status_code,
                "response_size": e.response_size,
                "referer":       e.referer,
                "user_agent":    e.user_agent,
                "source_file":   e.source_file,
            }
            for e in items
        ],
    }


# ── Логи: группировка по IP ───────────────────────────────────────────────────
@app.get("/api/logs/group-by-ip", tags=["logs"])
def group_by_ip(
    date_from:   Optional[str] = Query(None),
    date_to:     Optional[str] = Query(None),
    keyword:     Optional[str] = Query(None),
    status_code: Optional[int] = Query(None),
    limit:       int           = Query(100, ge=1, le=1000),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(
        LogEntry.ip_address,
        func.count(LogEntry.id).label("requests"),
        func.sum(LogEntry.response_size).label("bytes_total"),
        func.min(LogEntry.timestamp).label("first_seen"),
        func.max(LogEntry.timestamp).label("last_seen"),
    )
    q = _apply_filters(q, None, date_from, date_to, keyword, status_code, None)
    rows = q.group_by(LogEntry.ip_address).order_by(func.count(LogEntry.id).desc()).limit(limit).all()

    return [
        {
            "ip_address":  r.ip_address,
            "requests":    r.requests,
            "bytes_total": r.bytes_total or 0,
            "first_seen":  r.first_seen.isoformat() if r.first_seen else None,
            "last_seen":   r.last_seen.isoformat() if r.last_seen else None,
        }
        for r in rows
    ]


# ── Логи: группировка по дате ─────────────────────────────────────────────────
@app.get("/api/logs/group-by-date", tags=["logs"])
def group_by_date(
    ip:          Optional[str] = Query(None),
    date_from:   Optional[str] = Query(None),
    date_to:     Optional[str] = Query(None),
    keyword:     Optional[str] = Query(None),
    status_code: Optional[int] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    date_col = cast(LogEntry.timestamp, Date)
    q = db.query(
        date_col.label("date"),
        func.count(LogEntry.id).label("requests"),
        func.sum(LogEntry.response_size).label("bytes_total"),
    )
    q = _apply_filters(q, ip, date_from, date_to, keyword, status_code, None)
    rows = q.group_by(date_col).order_by(date_col.asc()).all()

    return [{"date": str(r.date), "requests": r.requests, "bytes_total": r.bytes_total or 0} for r in rows]


# ── Логи: список URL ──────────────────────────────────────────────────────────
@app.get("/api/logs/urls", tags=["logs"])
def list_urls(
    keyword:   Optional[str] = Query(None),
    date_from: Optional[str] = Query(None),
    date_to:   Optional[str] = Query(None),
    limit:     int           = Query(200, ge=1, le=2000),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(LogEntry.url, func.count(LogEntry.id).label("hits"))
    q = _apply_filters(q, None, date_from, date_to, keyword, None, None)
    rows = q.group_by(LogEntry.url).order_by(func.count(LogEntry.id).desc()).limit(limit).all()
    return [{"url": r.url, "hits": r.hits} for r in rows]


# ── Логи: одна запись ─────────────────────────────────────────────────────────
@app.get("/api/logs/{entry_id}", tags=["logs"])
def get_log(entry_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    e = db.query(LogEntry).filter(LogEntry.id == entry_id).first()
    if not e:
        raise HTTPException(404, "Запись не найдена")
    return {
        "id":            e.id,
        "ip_address":    e.ip_address,
        "timestamp":     e.timestamp.isoformat() if e.timestamp else None,
        "method":        e.method,
        "url":           e.url,
        "protocol":      e.protocol,
        "status_code":   e.status_code,
        "response_size": e.response_size,
        "referer":       e.referer,
        "user_agent":    e.user_agent,
        "source_file":   e.source_file,
        "raw_line":      e.raw_line,
    }


# ── Статика (фронтенд) ────────────────────────────────────────────────────────
_frontend = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "frontend")
if os.path.isdir(_frontend):
    app.mount("/", StaticFiles(directory=_frontend, html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host=_cfg.get("server", {}).get("host", "0.0.0.0"),
                port=_cfg.get("server", {}).get("port", 8000), reload=True)
