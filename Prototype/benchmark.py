"""Дополнительный замер НФТ1 на 10 000 экземплярах. Не меняет рабочую базу."""
import json
import platform
import sqlite3
import sys
import threading
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from urllib.parse import quote

from database import connect, write
from server import LocalServer


def measure():
    with TemporaryDirectory() as temp:
        path = Path(temp) / "catalog.sqlite3"
        with LocalServer(path) as server:
            with connect(path) as db, write(db):
                db.execute("DELETE FROM loans")
                db.execute("DELETE FROM books")
                db.executemany(
                    "INSERT INTO books VALUES (?, ?, ?, ?, ?)",
                    ((f"L{n:05}", f"Сборник {n:05}", f"Автор {n % 100:03}",
                      2000 + n % 25, "82") for n in range(10000)),
                )
                assert db.execute("SELECT COUNT(*) FROM books").fetchone()[0] == 10000
            thread = threading.Thread(target=server.serve_forever, args=(0.02,))
            thread.start()
            samples = []
            try:
                for i in range(100):
                    n = i * 97
                    query = (f"L{n:05}", f"Сборник {n:05}", f"Автор {i:03}", "Нет совпадений")[i % 4]
                    url = "/api/books?q=" + quote(query)
                    connection = HTTPConnection("127.0.0.1", server.server_port, timeout=30)
                    try:
                        start = perf_counter_ns()
                        connection.request("GET", url)
                        response = connection.getresponse()
                        result = json.loads(response.read())
                        elapsed = (perf_counter_ns() - start) / 1e6
                        if response.status != 200 or len(result) != (1, 1, 100, 0)[i % 4]:
                            raise RuntimeError(f"Некорректный результат пробы {i+1}")
                        samples.append(elapsed)
                    finally:
                        connection.close()
            finally:
                server.shutdown()
                thread.join()
    print("LibApp 1.0 · НФТ1 · Дополнительный замер локального API")
    print(platform.system(), platform.machine(), "Python", sys.version.split()[0], "SQLite", sqlite3.sqlite_version)
    print("10 000 экземпляров, один клиент, 100 запросов последовательно без прогрева.")
    print("По 25 запросов на код, заглавие, автора и отсутствие совпадений.")
    print("От отправки запроса до разбора ответа JSON. Отрисовка браузера не учитывается.")
    print("95-е время по возрастанию, мс =", round(sorted(samples)[94], 2))
    print("Максимум, мс =", round(max(samples), 2))
    print("Уложились в 2 с =", sum(t <= 2000 for t in samples), "из 100.")
    print("Значения в исходном порядке, мс")
    for start in range(0, 100, 10):
        print("  ".join(f"{n:.2f}" for n in samples[start:start + 10]))


if __name__ == "__main__":
    measure()
