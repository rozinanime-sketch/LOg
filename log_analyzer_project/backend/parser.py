"""
Парсер логов Apache Combined Log Format.
Формат: %h %l %u %t "%r" %>s %b "%{Referer}i" "%{User-Agent}i"
"""
import re
import os
import glob
import json
import logging
from datetime import datetime
from typing import Generator, Optional

from sqlalchemy.orm import Session
from models import LogEntry

logger = logging.getLogger(__name__)

COMBINED_LOG_RE = re.compile(
    r'(?P<ip>\S+)\s+'
    r'\S+\s+'
    r'\S+\s+'
    r'\[(?P<time>[^\]]+)\]\s+'
    r'"(?P<request>[^"]*?)"\s+'
    r'(?P<status>\d{3})\s+'
    r'(?P<size>\S+)'
    r'(?:\s+"(?P<referer>[^"]*)")?'
    r'(?:\s+"(?P<agent>[^"]*)")?'
)

TIME_FORMAT = "%d/%b/%Y:%H:%M:%S %z"

# config.json лежит рядом с parser.py
_CFG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")


def _load_cfg() -> dict:
    with open(_CFG_PATH, encoding="utf-8") as f:
        return json.load(f)


def _parse_line(line: str, source_file: str) -> Optional[LogEntry]:
    line = line.strip()
    if not line:
        return None
    m = COMBINED_LOG_RE.match(line)
    if not m:
        logger.debug("Не удалось разобрать строку: %s", line[:120])
        return None

    try:
        ts = datetime.strptime(m.group("time"), TIME_FORMAT).replace(tzinfo=None)
    except ValueError:
        logger.warning("Неверный timestamp: %s", line[:120])
        return None

    parts  = m.group("request").split(maxsplit=2)
    method = parts[0] if len(parts) >= 1 else ""
    url    = parts[1] if len(parts) >= 2 else m.group("request")
    proto  = parts[2] if len(parts) >= 3 else ""

    size_raw = m.group("size")
    size = 0 if size_raw == "-" else int(size_raw)

    return LogEntry(
        ip_address    = m.group("ip"),
        timestamp     = ts,
        method        = method[:10],
        url           = url[:2048],
        protocol      = proto[:20],
        status_code   = int(m.group("status")),
        response_size = size,
        referer       = (m.group("referer") or "")[:2048],
        user_agent    = (m.group("agent") or "")[:1024],
        source_file   = source_file,
        raw_line      = line[:4096],
    )


def _iter_lines(filepath: str) -> Generator[str, None, None]:
    try:
        encoding = _load_cfg()["logs"].get("encoding", "utf-8")
    except Exception:
        encoding = "utf-8"
    with open(filepath, encoding=encoding, errors="replace") as f:
        yield from f


def parse_file(filepath: str, db: Session) -> dict:
    stats = {"file": filepath, "parsed": 0, "inserted": 0, "skipped": 0, "errors": 0}
    batch: list[LogEntry] = []

    existing = {
        row[0] for row in
        db.query(LogEntry.raw_line).filter(LogEntry.source_file == filepath).all()
    }

    for line in _iter_lines(filepath):
        stats["parsed"] += 1
        stripped = line.strip()
        if stripped in existing:
            stats["skipped"] += 1
            continue
        entry = _parse_line(line, filepath)
        if entry is None:
            stats["errors"] += 1
            continue
        batch.append(entry)
        if len(batch) >= 500:
            db.bulk_save_objects(batch)
            db.commit()
            stats["inserted"] += len(batch)
            batch.clear()

    if batch:
        db.bulk_save_objects(batch)
        db.commit()
        stats["inserted"] += len(batch)

    return stats


def parse_all(db: Session) -> list[dict]:
    try:
        cfg = _load_cfg()["logs"]
    except Exception as e:
        logger.error("Не удалось прочитать конфиг: %s", e)
        return [{"error": str(e)}]

    log_dir = cfg.get("directory", "./logs")
    mask    = cfg.get("file_mask", "*.log")
    # Путь относительно каталога backend
    base_dir = os.path.dirname(os.path.abspath(__file__))
    pattern  = os.path.join(base_dir, log_dir, mask) if not os.path.isabs(log_dir) else os.path.join(log_dir, mask)
    files    = glob.glob(pattern)

    if not files:
        logger.warning("Файлы логов не найдены: %s", pattern)

    results = []
    for f in files:
        try:
            results.append(parse_file(f, db))
        except Exception as exc:
            logger.error("Ошибка при парсинге %s: %s", f, exc)
            results.append({"file": f, "error": str(exc)})

    return results
