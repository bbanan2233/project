"""Общий доступ к учебной SQLite. У каждого запроса своё соединение."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import date
from pathlib import Path

BASE = Path(__file__).resolve().parent
TODAY = date(2026, 12, 18)
DB_FILE = BASE / "libapp_demo.sqlite3"


class Problem(Exception):
    """Сообщение, пригодное для показа пользователю."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


@contextmanager
def connect(path):
    db = sqlite3.connect(path, timeout=10.0, isolation_level=None)
    try:
        db.execute("PRAGMA foreign_keys = ON")
        db.row_factory = sqlite3.Row
        db.create_function("fold", 1, lambda x: str(x).casefold())
        yield db
    finally:
        db.close()


@contextmanager
def write(db):
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.commit()
    except Exception:
        db.rollback()
        raise


def reset(db):
    """Полная замена только демоданных, целиком или с откатом."""
    data = json.loads((BASE / "seed.json").read_text(encoding="utf-8"))
    with write(db):
        db.execute("DELETE FROM loans")
        db.execute("DELETE FROM books")
        db.execute("DELETE FROM readers")
        db.executemany("INSERT INTO readers VALUES (:reader_id, :fio, :group_name)", data["readers"])
        db.executemany("INSERT INTO books VALUES (:book_code, :title, :author, :year, :udk)", data["books"])
        db.executemany(
            "INSERT INTO loans VALUES (:loan_id, :reader_id, :book_code, :issue_date, :due_date, :return_date)",
            data["loans"],
        )
        db.execute("PRAGMA user_version = 1")
    return {"ok": True}


def prepare(path):
    with connect(path) as db:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version not in (0, 1):
            raise RuntimeError("Неизвестная версия базы LibApp.")
        if version == 0:
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table'").fetchone():
                raise RuntimeError("В выбранном файле уже есть таблицы другой базы.")
            db.executescript((BASE / "schema.sql").read_text(encoding="utf-8"))
            reset(db)
