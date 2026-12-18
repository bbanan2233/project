"""Проверки на временной SQLite и настоящих HTTP-запросах, без изменения демобазы."""
import http.client
import io
import subprocess
import sys
from contextlib import contextmanager, redirect_stderr
import json
import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote

from database import connect
from server import LocalServer


def child_server(path):
    """Отдельный процесс для проверки штатного перезапуска Python."""
    with LocalServer(Path(path)) as httpd:
        worker = threading.Thread(target=httpd.serve_forever, args=(0.02,))
        worker.start()
        print(httpd.server_port, flush=True)
        try:
            sys.stdin.readline()
        finally:
            httpd.shutdown()
            worker.join()


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / "test.sqlite3"
        if self._testMethodName != "test_nft3_restart":
            self.start()
            self.addCleanup(self.stop)

    def start(self):
        self.httpd = LocalServer(self.db)
        self.thread = threading.Thread(target=self.httpd.serve_forever, args=(0.02,))
        self.thread.start()
        self.port = self.httpd.server_port

    @contextmanager
    def process(self):
        cmd = [sys.executable, "-B", "-c",
               "import sys; from test_libapp import child_server; child_server(sys.argv[1])",
               str(self.db)]
        with subprocess.Popen(cmd, cwd=Path(__file__).parent, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, text=True) as server:
            try:
                self.port = int(server.stdout.readline())
                yield server.pid
            finally:
                if server.poll() is None:
                    server.stdin.close()
                self.assertEqual(server.wait(timeout=12), 0)

    def stop(self):
        self.httpd.shutdown()
        self.thread.join()
        self.httpd.server_close()

    def api(self, route, payload=None):
        client = http.client.HTTPConnection("127.0.0.1", self.port, timeout=16)
        try:
            if payload is None:
                client.request("GET", "/api/" + route)
            else:
                client.request("POST", "/api/" + route, json.dumps(payload),
                               {"Content-Type": "application/json"})
            response = client.getresponse()
            return response.status, json.loads(response.read())
        finally:
            client.close()

    def issue(self, reader="R001", code="B001", days=14):
        return self.api("loans", {"reader_id": reader, "book_code": code, "days": days})

    def test_uc1_uc2(self):
        status, loan = self.issue()
        self.assertEqual((status, loan["loan_id"], loan["due_date"]), (201, 2, "2027-01-01"))
        self.assertFalse(self.api("books?q=B001")[1][0]["available"])
        self.assertEqual(self.issue()[0], 409)
        self.assertEqual(self.api("loans/2/return", {})[0], 200)
        self.assertEqual(self.api("loans/2/return", {})[0], 409)
        self.assertEqual(self.api("loans/900/return", {})[0], 404)
        self.assertTrue(self.api("books?q=B001")[1][0]["available"])
        self.assertEqual(self.issue()[1]["loan_id"], 3)
        rows = self.api("loans")[1]
        self.assertEqual([x["loan_id"] for x in rows], [3, 2, 1])
        self.assertEqual(rows[1]["return_date"], "2026-12-18")

    def test_uc3(self):
        for term in ["ВОЙНА", "толстой", "B001", "1869"]:
            result = self.api("books?q=" + quote(term))[1]
            self.assertEqual([r["book_code"] for r in result], ["B001"])
        self.assertEqual(self.api("books?q=404-not-found")[1], [])
        self.assertEqual(len(self.api("readers?q=" + quote("иван"))[1]), 1)

    def test_uc4_uc5(self):
        data = self.api("overdue")[1]
        self.assertEqual([(i["book_code"], i["days_overdue"]) for i in data], [("B002", 3)])
        with connect(self.db) as db:
            db.execute("INSERT INTO loans VALUES(2, 'R001', 'B001', '2026-12-04', '2026-12-18', NULL)")
        self.assertEqual(len(self.api("overdue")[1]), 1)
        self.assertEqual(self.api("loans/1/return", {})[0], 200)
        self.assertEqual(self.api("overdue")[1], [])
        self.assertEqual(len(self.api("loans")[1]), 2)

    def test_bad_input_and_deadline(self):
        self.assertEqual(self.issue(reader="R999")[0], 404)
        self.assertEqual(self.issue(code="B999")[0], 404)
        for days in [-1, 0, 91, True, 3.5, "14", None]:
            self.assertEqual(self.issue(days=days)[0], 400)
        self.assertEqual(len(self.api("loans")[1]), 1)
        self.assertEqual(self.issue(days=1)[1]["due_date"], "2026-12-19")
        self.assertEqual(self.issue(code="B003", days=90)[1]["due_date"], "2027-03-18")

    def test_schema_constraints(self):
        with connect(self.db) as db:
            for values in [
                ("RXXX", "B001", "2026-12-01", "2026-12-02", None),
                ("R001", "BXXX", "2026-12-01", "2026-12-02", None),
                ("R001", "B002", "2026-12-01", "2026-12-02", None),
                ("R001", "B001", "2026-12-01", "2026-12-01", None),
                ("R001", "B001", "2026-12-01", "2027-05-01", None),
                ("R001", "B001", "2026-12-01", "2026-12-02", "2026-11-30"),
                ("R001", "B001", "2026-02-31", "2026-03-04", None),
            ]:
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute("INSERT INTO loans VALUES (2, ?, ?, ?, ?, ?)", values)
            db.execute("UPDATE loans SET return_date = '2026-12-18' WHERE loan_id=1")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE loans SET return_date = NULL WHERE loan_id=1")
            self.assertEqual(list(db.execute("PRAGMA foreign_key_check")), [])
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")

    def test_rollback_on_write_error(self):
        with connect(self.db) as db:
            db.execute("""CREATE TRIGGER reject_test_issue AFTER INSERT ON loans
                          BEGIN SELECT RAISE(ABORT, 'Учебный отказ записи'); END""")
        log = io.StringIO()
        with redirect_stderr(log):
            self.assertEqual(self.issue()[0], 500)
        self.assertIn("Учебный отказ записи", log.getvalue())
        self.assertTrue(self.api("books?q=B001")[1][0]["available"])
        self.assertEqual(len(self.api("loans")[1]), 1)

    def test_nft2_concurrent_issue(self):
        gate = threading.Barrier(20, timeout=10)
        def attempt(i):
            gate.wait()
            return self.issue(reader=f"R00{i % 5 + 1}")
        with ThreadPoolExecutor(max_workers=20) as pool:
            responses = list(pool.map(attempt, range(20)))
        codes = sorted(status for status, value in responses)
        self.assertEqual(codes, [201] + [409] * 19)
        self.assertTrue(all("уже выдан" in r["error"] for s, r in responses if s == 409))
        open_loans = [x for x in self.api("loans")[1] if x["book_code"] == "B001" and x["return_date"] is None]
        self.assertEqual(len(open_loans), 1)
        print("НФТ2 · 20 запросов к одному экземпляру, 1 успех, 19 отказов HTTP 409, 1 открытая запись.")

    def test_nft3_restart(self):
        before = []
        with self.process() as first_pid:
            for i in range(10):
                code, loan = self.issue(reader=f"R00{i % 5 + 1}")
                self.assertEqual(code, 201)
                code, returned = self.api(f"loans/{loan['loan_id']}/return", {})
                self.assertEqual((code, returned["return_date"]), (200, "2026-12-18"))
                before.append(returned)
        with self.process() as second_pid:
            after = {x["loan_id"]: x for x in self.api("loans")[1]}
            for row in before:
                restored = after[row["loan_id"]]
                self.assertEqual(row, {k: restored[k] for k in row})
        print(f"НФТ3 · процессы Python {first_pid} и {second_pid}. Из SQLite прочитаны все 10 возвратов, потеряно 0.")

    def test_reset(self):
        self.issue()
        self.assertNotEqual(self.api("reset", {})[0], 200)
        self.assertEqual(len(self.api("loans")[1]), 2)
        self.assertEqual(self.api("reset", {"confirm": True})[0], 200)
        self.assertEqual(len(self.api("loans")[1]), 1)
        self.assertEqual(self.issue()[1]["loan_id"], 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
