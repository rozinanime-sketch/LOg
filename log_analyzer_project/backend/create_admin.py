import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from database import SessionLocal
from models import User, init_db
from auth import get_password_hash


def create_admin(username="admin", password="admin123"):
    init_db()
    db = SessionLocal()
    try:
        if db.query(User).filter(User.username == username).first():
            print(f"[!] Пользователь '{username}' уже существует.")
            return
        db.add(User(username=username, hashed_password=get_password_hash(password)))
        db.commit()
        print(f"[✓] Пользователь '{username}' создан, пароль: '{password}'")
    finally:
        db.close()


if __name__ == "__main__":
    # Можно передать логин/пароль аргументами: python create_admin.py myuser mypass
    u = sys.argv[1] if len(sys.argv) > 1 else "admin"
    p = sys.argv[2] if len(sys.argv) > 2 else "admin123"
    create_admin(u, p)
