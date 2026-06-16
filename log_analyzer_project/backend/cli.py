#!/usr/bin/env python3
"""
Log Analyzer — консольный интерфейс
Запуск: python cli.py
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from datetime import datetime
from typing import Optional

from sqlalchemy import func, cast, Date
from sqlalchemy.orm import Session

from database import SessionLocal
from models import LogEntry, init_db
from parser import parse_all


# ── Цвета ANSI ────────────────────────────────────────────────
class C:
    RESET  = "\033[0m"
    BOLD   = "\033[1m"
    DIM    = "\033[2m"
    RED    = "\033[91m"
    GREEN  = "\033[92m"
    YELLOW = "\033[93m"
    BLUE   = "\033[94m"
    CYAN   = "\033[96m"
    WHITE  = "\033[97m"


def clr(text, *codes):
    return "".join(codes) + str(text) + C.RESET


def fmt_bytes(b):
    if not b:
        return "0 B"
    for unit in ("B", "KB", "MB", "GB"):
        if b < 1024:
            return f"{b:.1f} {unit}"
        b /= 1024
    return f"{b:.1f} GB"


def fmt_date(dt):
    return dt.strftime("%Y-%m-%d %H:%M:%S") if dt else "—"


def status_color(code):
    if code >= 500:
        return clr(code, C.RED, C.BOLD)
    if code >= 400:
        return clr(code, C.YELLOW, C.BOLD)
    if code >= 300:
        return clr(code, C.CYAN)
    return clr(code, C.GREEN, C.BOLD)


def hr(char="─", width=80):
    print(clr(char * width, C.DIM))


def header(title):
    print()
    hr()
    print(clr(f"  {title}", C.BOLD, C.BLUE))
    hr()


def pause():
    input(clr("\n  Нажмите Enter для продолжения…", C.DIM))


# ── Ввод дат ──────────────────────────────────────────────────
def ask_date(prompt) -> Optional[datetime]:
    while True:
        s = input(clr(f"  {prompt} (ГГГГ-ММ-ДД или пусто): ", C.CYAN)).strip()
        if not s:
            return None
        try:
            return datetime.fromisoformat(s)
        except ValueError:
            print(clr("  ⚠ Неверный формат. Пример: 2026-06-09", C.RED))


def ask_str(prompt) -> Optional[str]:
    v = input(clr(f"  {prompt} (или пусто): ", C.CYAN)).strip()
    return v or None


# ── Фильтры ───────────────────────────────────────────────────
def apply_filters(q, ip=None, date_from=None, date_to=None,
                  keyword=None, status_code=None):
    if ip:
        q = q.filter(LogEntry.ip_address == ip)
    if date_from:
        q = q.filter(LogEntry.timestamp >= date_from)
    if date_to:
        q = q.filter(LogEntry.timestamp <= date_to)
    if status_code:
        q = q.filter(LogEntry.status_code == status_code)
    if keyword:
        kw = f"%{keyword}%"
        q = q.filter(
            LogEntry.url.ilike(kw) |
            LogEntry.ip_address.ilike(kw) |
            LogEntry.user_agent.ilike(kw)
        )
    return q


def ask_filters():
    print(clr("\n  Фильтры (оставьте пустым чтобы пропустить):", C.BOLD))
    ip          = ask_str("IP-адрес")
    date_from   = ask_date("С даты")
    date_to     = ask_date("По дату")
    keyword     = ask_str("Ключевое слово (URL / IP / агент)")
    st_raw      = input(clr("  Статус-код (или пусто): ", C.CYAN)).strip()
    status_code = int(st_raw) if st_raw.isdigit() else None
    return ip, date_from, date_to, keyword, status_code


# ══════════════════════════════════════════════════════════════
#  ДЕЙСТВИЯ
# ══════════════════════════════════════════════════════════════

def action_list(db: Session):
    header("Список записей")
    ip, date_from, date_to, keyword, status_code = ask_filters()

    limit_raw = input(clr("  Показать записей (по умолчанию 50): ", C.CYAN)).strip()
    limit = int(limit_raw) if limit_raw.isdigit() else 50

    q = db.query(LogEntry)
    q = apply_filters(q, ip, date_from, date_to, keyword, status_code)
    total = q.count()
    items = q.order_by(LogEntry.timestamp.desc()).limit(limit).all()

    print(f"\n  {clr('Найдено:', C.BOLD)} {clr(total, C.WHITE, C.BOLD)} записей "
          f"(показано {len(items)})\n")

    if not items:
        print(clr("  Записей не найдено.", C.YELLOW))
        pause()
        return

    # Заголовок таблицы
    print(clr(
        f"  {'ID':>5}  {'IP':<16}  {'Время':<20}  {'М':<6}  "
        f"{'URL':<35}  {'Ст':>4}  {'Размер':>9}",
        C.BOLD, C.DIM
    ))
    hr("─", 100)

    for e in items:
        url_short = (e.url or "")[:35].ljust(35)
        print(
            f"  {clr(e.id, C.DIM):>8}  "
            f"{clr(e.ip_address or '—', C.CYAN):<25}  "
            f"{fmt_date(e.timestamp):<20}  "
            f"{clr(e.method or '—', C.YELLOW):<15}  "
            f"{url_short}  "
            f"{status_color(e.status_code):>4}  "
            f"{fmt_bytes(e.response_size):>9}"
        )

    # Выбор записи для детального просмотра
    print()
    choice = input(clr("  Введите ID для просмотра деталей (или Enter): ", C.CYAN)).strip()
    if choice.isdigit():
        action_detail(db, int(choice))
    else:
        pause()


def action_detail(db: Session, entry_id: int = None):
    if entry_id is None:
        header("Детали записи")
        raw = input(clr("  Введите ID записи: ", C.CYAN)).strip()
        if not raw.isdigit():
            print(clr("  ⚠ Неверный ID", C.RED))
            pause()
            return
        entry_id = int(raw)

    e = db.query(LogEntry).filter(LogEntry.id == entry_id).first()
    if not e:
        print(clr(f"\n  ⚠ Запись #{entry_id} не найдена.", C.RED))
        pause()
        return

    header(f"Запись #{e.id}")
    fields = [
        ("ID",          e.id),
        ("IP-адрес",    e.ip_address),
        ("Время",       fmt_date(e.timestamp)),
        ("Метод",       e.method),
        ("URL",         e.url),
        ("Протокол",    e.protocol),
        ("Статус",      e.status_code),
        ("Размер",      fmt_bytes(e.response_size)),
        ("Referer",     e.referer or "—"),
        ("User-Agent",  e.user_agent or "—"),
        ("Файл",        e.source_file or "—"),
    ]
    for k, v in fields:
        print(f"  {clr(k + ':', C.DIM):<20} {clr(v, C.WHITE)}")

    print(f"\n  {clr('Сырая строка:', C.DIM)}")
    print(f"  {clr(e.raw_line or '(нет)', C.BLUE)}")
    pause()


def action_group_ip(db: Session):
    header("Группировка по IP")
    ip, date_from, date_to, keyword, status_code = ask_filters()

    q = db.query(
        LogEntry.ip_address,
        func.count(LogEntry.id).label("requests"),
        func.sum(LogEntry.response_size).label("bytes_total"),
        func.min(LogEntry.timestamp).label("first_seen"),
        func.max(LogEntry.timestamp).label("last_seen"),
    )
    q = apply_filters(q, ip, date_from, date_to, keyword, status_code)
    rows = q.group_by(LogEntry.ip_address)\
            .order_by(func.count(LogEntry.id).desc())\
            .limit(100).all()

    if not rows:
        print(clr("\n  Данных не найдено.", C.YELLOW))
        pause()
        return

    print(clr(
        f"\n  {'IP':<18}  {'Запросов':>10}  {'Трафик':>10}  "
        f"{'Первый':>20}  {'Последний':>20}",
        C.BOLD, C.DIM
    ))
    hr("─", 90)

    for r in rows:
        print(
            f"  {clr(r.ip_address or '—', C.CYAN):<25}  "
            f"{clr(r.requests, C.WHITE):>10}  "
            f"{fmt_bytes(r.bytes_total or 0):>10}  "
            f"{fmt_date(r.first_seen):>20}  "
            f"{fmt_date(r.last_seen):>20}"
        )
    pause()


def action_group_date(db: Session):
    header("Группировка по дате")
    ip, date_from, date_to, keyword, status_code = ask_filters()

    date_col = cast(LogEntry.timestamp, Date)
    q = db.query(
        date_col.label("date"),
        func.count(LogEntry.id).label("requests"),
        func.sum(LogEntry.response_size).label("bytes_total"),
    )
    q = apply_filters(q, ip, date_from, date_to, keyword, status_code)
    rows = q.group_by(date_col).order_by(date_col.asc()).all()

    if not rows:
        print(clr("\n  Данных не найдено.", C.YELLOW))
        pause()
        return

    print(clr(
        f"\n  {'Дата':<12}  {'Запросов':>10}  {'Трафик':>10}",
        C.BOLD, C.DIM
    ))
    hr("─", 40)

    for r in rows:
        print(
            f"  {clr(str(r.date), C.CYAN):<12}  "
            f"{clr(r.requests, C.WHITE):>10}  "
            f"{fmt_bytes(r.bytes_total or 0):>10}"
        )
    pause()


def action_urls(db: Session):
    header("Список URL")
    keyword   = ask_str("Ключевое слово для фильтрации URL")
    date_from = ask_date("С даты")
    date_to   = ask_date("По дату")

    q = db.query(LogEntry.url, func.count(LogEntry.id).label("hits"))
    if keyword:
        q = q.filter(LogEntry.url.ilike(f"%{keyword}%"))
    if date_from:
        q = q.filter(LogEntry.timestamp >= date_from)
    if date_to:
        q = q.filter(LogEntry.timestamp <= date_to)

    rows = q.group_by(LogEntry.url)\
            .order_by(func.count(LogEntry.id).desc())\
            .limit(50).all()

    if not rows:
        print(clr("\n  URL не найдены.", C.YELLOW))
        pause()
        return

    print(clr(f"\n  {'#':>4}  {'Хитов':>7}  URL", C.BOLD, C.DIM))
    hr("─", 80)

    for i, r in enumerate(rows, 1):
        print(f"  {clr(i, C.DIM):>7}  {clr(r.hits, C.GREEN):>7}  {clr(r.url, C.WHITE)}")

    print()
    choice = input(clr("  Введите номер для просмотра записей по URL (или Enter): ", C.CYAN)).strip()
    if choice.isdigit():
        idx = int(choice) - 1
        if 0 <= idx < len(rows):
            selected_url = rows[idx].url
            print(f"\n  {clr('Записи для:', C.BOLD)} {clr(selected_url, C.CYAN)}\n")
            entries = db.query(LogEntry)\
                        .filter(LogEntry.url == selected_url)\
                        .order_by(LogEntry.timestamp.desc())\
                        .limit(20).all()
            print(clr(f"  {'ID':>5}  {'IP':<16}  {'Время':<20}  {'Ст':>4}  {'Размер':>9}", C.DIM))
            hr("─", 70)
            for e in entries:
                print(
                    f"  {clr(e.id, C.DIM):>8}  "
                    f"{clr(e.ip_address, C.CYAN):<25}  "
                    f"{fmt_date(e.timestamp):<20}  "
                    f"{status_color(e.status_code):>4}  "
                    f"{fmt_bytes(e.response_size):>9}"
                )
    pause()


def action_parse(db: Session):
    header("Запуск парсинга")
    print(clr("  Ищу лог-файлы и импортирую новые записи…\n", C.YELLOW))
    results = parse_all(db)

    if not results:
        print(clr("  ⚠ Файлы не найдены. Проверьте config.json → logs.directory", C.RED))
        pause()
        return

    print(clr(
        f"  {'Файл':<40}  {'Строк':>7}  {'Добавлено':>10}  {'Пропущено':>10}  {'Ошибок':>7}",
        C.BOLD, C.DIM
    ))
    hr("─", 85)

    for r in results:
        if "error" in r:
            print(f"  {clr(os.path.basename(r.get('file','?')), C.RED):<40}  "
                  f"{clr('ОШИБКА: ' + r['error'], C.RED)}")
        else:
            fname = os.path.basename(r["file"])[:40].ljust(40)
            print(
                f"  {clr(fname, C.WHITE):<47}  "
                f"{r['parsed']:>7}  "
                f"{clr(r['inserted'], C.GREEN):>13}  "
                f"{clr(r['skipped'], C.DIM):>13}  "
                f"{clr(r['errors'], C.RED if r['errors'] else C.DIM):>10}"
            )

    total_added = sum(r.get("inserted", 0) for r in results if "error" not in r)
    print(f"\n  {clr('Итого добавлено:', C.BOLD)} {clr(total_added, C.GREEN, C.BOLD)} записей")
    pause()


# ══════════════════════════════════════════════════════════════
#  ГЛАВНОЕ МЕНЮ
# ══════════════════════════════════════════════════════════════

MENU = [
    ("1", "Список записей",          action_list),
    ("2", "Группировка по IP",       action_group_ip),
    ("3", "Группировка по дате",     action_group_date),
    ("4", "Список URL",              action_urls),
    ("5", "Детали записи по ID",     action_detail),
    ("6", "Запустить парсинг",       action_parse),
    ("0", "Выход",                   None),
]


def main():
    init_db()
    db = SessionLocal()

    try:
        while True:
            os.system("clear")
            print(clr(r"""
  ██╗      ██████╗  ██████╗      █████╗ ███╗   ██╗ █████╗ ██╗  ██╗   ██╗███████╗███████╗██████╗
  ██║     ██╔═══██╗██╔════╝     ██╔══██╗████╗  ██║██╔══██╗██║  ╚██╗ ██╔╝╚══███╔╝██╔════╝██╔══██╗
  ██║     ██║   ██║██║  ███╗    ███████║██╔██╗ ██║███████║██║   ╚████╔╝   ███╔╝ █████╗  ██████╔╝
  ██║     ██║   ██║██║   ██║    ██╔══██║██║╚██╗██║██╔══██║██║    ╚██╔╝   ███╔╝  ██╔══╝  ██╔══██╗
  ███████╗╚██████╔╝╚██████╔╝    ██║  ██║██║ ╚████║██║  ██║███████╗██║   ███████╗███████╗██║  ██║
  ╚══════╝ ╚═════╝  ╚═════╝     ╚═╝  ╚═╝╚═╝  ╚═══╝╚═╝  ╚═╝╚══════╝╚═╝   ╚══════╝╚══════╝╚═╝  ╚═╝
            """, C.BLUE, C.BOLD))

            total = db.query(func.count(LogEntry.id)).scalar()
            print(f"  {clr('Записей в БД:', C.DIM)} {clr(total, C.WHITE, C.BOLD)}\n")
            hr()

            for key, label, _ in MENU:
                icon = "→" if key != "0" else "✕"
                color = C.RED if key == "0" else C.CYAN
                print(f"  {clr(f'[{key}]', color, C.BOLD)}  {clr(icon, C.DIM)} {label}")

            hr()
            choice = input(clr("\n  Выберите пункт: ", C.BOLD)).strip()

            action = next((fn for k, _, fn in MENU if k == choice), None)

            if choice == "0":
                print(clr("\n  До свидания!\n", C.GREEN))
                break
            elif action:
                action(db)
            else:
                print(clr("\n  ⚠ Неверный выбор.", C.RED))
                import time; time.sleep(1)

    finally:
        db.close()


if __name__ == "__main__":
    main()