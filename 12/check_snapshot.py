"""ПЗ №12 · LibApp. Проверка снимка на изолированной учебной БД.

Из корня распакованного архива запустить python 12/check_snapshot.py
или указать путь к папке Prototype первым аргументом.
Скрипт загружает версию схемы и фиктивные данные из Prototype.
Демонстрационная и рабочая БД не открываются. Все создаваемые файлы временные.
"""

from contextlib import closing
from pathlib import Path
import platform
import sqlite3
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
demo = (Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "Prototype")
if not (demo / 'database.py').is_file():
    sys.exit('Укажите первым аргументом папку Prototype из распакованного комплекта.')
sys.path.insert(0, str(demo.resolve()))
from database import prepare, connect
from circulation import issue, accept_return


def contents(db):
    """Читаем все прикладные строки и определения таблиц, триггеров и индексов."""
    queries = [
        "SELECT * FROM readers ORDER BY reader_id",
        "SELECT * FROM books ORDER BY book_code",
        "SELECT * FROM loans ORDER BY loan_id",
        "SELECT name, type, sql FROM sqlite_master ORDER BY type, name",
    ]
    return [list(map(tuple, db.execute(q))) for q in queries]


def verify():
    check = unittest.TestCase()
    print("LibApp / ПЗ 12 / Р4. Контрольное восстановление учебной базы")
    print("Python", platform.python_version(), "/ SQLite", sqlite3.sqlite_version)
    with tempfile.TemporaryDirectory() as work:
        source, snapshot, restored = [Path(work) / x for x in ('original.db', 'copy.db', 'restored.db')]
        prepare(source)
        with connect(source) as db:
            for i in range(10):
                form = {'reader_id': f'R00{i % 5 + 1}', 'book_code': 'B001', 'days': 14}
                loan = issue(db, form)
                accepted = accept_return(db, loan['loan_id'])
                check.assertEqual(accepted['return_date'], '2026-12-18')
            expected = contents(db)
            check.assertEqual([len(x) for x in expected[:3]], [5, 5, 11])
            print("В снимке 5 читателей, 5 книг, 11 выдач. Из них 10 закрыты.")
            with closing(sqlite3.connect(snapshot)) as target:
                db.backup(target)
            new_loan = issue(db, form)
            check.assertEqual(new_loan['loan_id'], 12)
            print("После снимка подтверждена ещё одна выдача, номер 12.")
        with closing(sqlite3.connect(snapshot.as_uri() + '?mode=ro', uri=True)) as copy:
            with closing(sqlite3.connect(restored)) as target:
                copy.backup(target)
        with connect(restored) as db:
            check.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            check.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])
            check.assertEqual(contents(db), expected)
            check.assertEqual(db.execute('SELECT COUNT(*) FROM loans WHERE loan_id=12').fetchone()[0], 0)
            print("PRAGMA integrity_check = ok. Нарушений внешних ключей 0.")
            print("Совпали все строки трёх таблиц, триггеры и индексы на момент снимка.")
            print("Выдача 12 отсутствует в восстановленной БД, как и ожидалось.")
    print("Проверка пройдена. Временная база и копии удалены.")
    print("Граница опыта — разные файлы одной машины. Отказ диска и время переноса на другой ПК не проверялись.")


if __name__ == '__main__':
    verify()
