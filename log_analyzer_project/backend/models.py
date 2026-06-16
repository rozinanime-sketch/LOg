from sqlalchemy import Column, Integer, String, DateTime
from database import Base, engine


class User(Base):
    """Учётные записи пользователей приложения."""
    __tablename__ = "users"

    id              = Column(Integer, primary_key=True, index=True)
    username        = Column(String(64), unique=True, index=True, nullable=False)
    hashed_password = Column(String(256), nullable=False)


class LogEntry(Base):
    """Разобранные строки логов Apache."""
    __tablename__ = "log_entries"

    id            = Column(Integer, primary_key=True, index=True)
    ip_address    = Column(String(45),   index=True, nullable=False)
    timestamp     = Column(DateTime,     index=True, nullable=False)
    method        = Column(String(10))
    url           = Column(String(2048))
    protocol      = Column(String(20))
    status_code   = Column(Integer,      index=True, nullable=False)
    response_size = Column(Integer,      nullable=False, default=0)
    referer       = Column(String(2048))
    user_agent    = Column(String(1024))
    source_file   = Column(String(512))
    raw_line      = Column(String(4096))


def init_db():
    """Создать все таблицы (идемпотентно)."""
    Base.metadata.create_all(bind=engine)


if __name__ == "__main__":
    print("Инициализация таблиц…")
    init_db()
    print("Готово.")
