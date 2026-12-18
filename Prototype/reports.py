"""С4. Просрочки на рабочую дату и журнал со всей историей."""
from database import TODAY

BASE = """
 SELECT l.*, b.title, b.author, b.year, b.udk, r.fio, r.group_name,
        CASE WHEN l.return_date IS NULL AND l.due_date < :today
             THEN CAST(julianday(:today) - julianday(l.due_date) AS INTEGER)
             ELSE 0 END AS days_overdue
 FROM loans l
 JOIN readers r ON r.reader_id = l.reader_id
 JOIN books b ON b.book_code = l.book_code
"""


def history(db):
    return [dict(r) for r in db.execute(BASE + " ORDER BY l.loan_id DESC", {"today": TODAY.isoformat()})]


def overdue(db):
    clause = " WHERE l.return_date IS NULL AND l.due_date < :today ORDER BY l.due_date, l.loan_id"
    return [dict(r) for r in db.execute(BASE + clause, {"today": TODAY.isoformat()})]
