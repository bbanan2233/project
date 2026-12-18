"""С3. Выдача и возврат. Решение о записи всегда принимает сервер."""
import sqlite3
from datetime import timedelta

from database import TODAY, Problem, write


def issue(db, form):
    if set(form) != {"reader_id", "book_code", "days"}:
        raise Problem(400, "Нужны номер билета, инвентарный код и срок.")
    reader, book, days = form["reader_id"], form["book_code"], form["days"]
    if not isinstance(reader, str) or not isinstance(book, str):
        raise Problem(400, "Код экземпляра и номер билета должны быть строками.")
    if type(days) is not int or not 1 <= days <= 90:
        raise Problem(400, "Укажите целый срок от 1 до 90 дней.")
    with write(db):
        if not db.execute("SELECT 1 FROM readers WHERE reader_id=?", (reader,)).fetchone():
            raise Problem(404, "Читатель не найден. Проверьте номер билета.")
        if not db.execute("SELECT 1 FROM books WHERE book_code=?", (book,)).fetchone():
            raise Problem(404, "Экземпляр не найден. Проверьте инвентарный код.")
        due = TODAY + timedelta(days=days)
        try:
            cur = db.execute(
                """INSERT INTO loans(reader_id, book_code, issue_date, due_date)
                   VALUES (?, ?, ?, ?)""",
                (reader, book, TODAY.isoformat(), due.isoformat()),
            )
        except sqlite3.IntegrityError as exc:
            # При повторной выдаче нарушен частичный уникальный индекс.
            if db.execute("SELECT 1 FROM loans WHERE book_code=? AND return_date IS NULL", (book,)).fetchone():
                raise Problem(409, "Экземпляр уже выдан. Выберите другой.") from exc
            raise
        result = dict(db.execute("SELECT * FROM loans WHERE loan_id=?", (cur.lastrowid,)).fetchone())
    return result


def accept_return(db, number):
    with write(db):
        cur = db.execute(
            """UPDATE loans SET return_date=?
               WHERE loan_id=? AND return_date IS NULL AND issue_date<=?""",
            (TODAY.isoformat(), number, TODAY.isoformat()),
        )
        item = db.execute("SELECT * FROM loans WHERE loan_id=?", (number,)).fetchone()
        if not item:
            raise Problem(404, "Выдача не найдена.")
        if not cur.rowcount:
            if item["return_date"]:
                raise Problem(409, "Эта книга уже возвращена.")
            raise Problem(409, "Дата возврата не может быть раньше даты выдачи.")
    return dict(item)
