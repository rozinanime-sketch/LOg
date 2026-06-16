import json
import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase

# Загрузка конфигурации — ищем config.json рядом с этим файлом
_cfg_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
try:
    with open(_cfg_path, "r", encoding="utf-8") as f:
        config = json.load(f)
    DATABASE_URL = config.get("database_url", "postgresql://postgres:password@localhost:5432/apache_logs")
except (FileNotFoundError, json.JSONDecodeError) as e:
    print(f"[WARN] Не удалось прочитать config.json: {e}. Используется URL по умолчанию.")
    DATABASE_URL = "postgresql://postgres:password@localhost:5432/apache_logs"

# Для SQLite нужен дополнительный аргумент, для PostgreSQL — нет
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
