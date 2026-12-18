"""LibApp 1.0 · С1. Локальный HTTP-сервер для одного рабочего места."""
import argparse
import json
import re
import sqlite3
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import catalog
import circulation
import reports
from database import BASE, DB_FILE, Problem, connect, prepare, reset


class LocalServer(ThreadingHTTPServer):
    request_queue_size = 64
    daemon_threads = False

    def __init__(self, path=DB_FILE, port=0):
        self.database = path
        super().__init__(("127.0.0.1", port), Handler)
        try:
            prepare(path)
        except Exception:
            self.server_close()
            raise
        self.origin = "http://127.0.0.1:" + str(self.server_port)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        # Не дублируем поисковые запросы и имена читателей в консоли.
        pass

    def send(self, code, payload, kind="application/json"):
        if not isinstance(payload, bytes):
            payload = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(payload)

    def form(self):
        if self.headers.get_content_type() != "application/json":
            raise Problem(415, "Требуется формат JSON.")
        length = self.headers.get("Content-Length", "")
        if not length.isdecimal() or len(length) > 5 or int(length) > 4096:
            raise Problem(400, "Неверная длина запроса.")
        try:
            value = json.loads(self.rfile.read(int(length)).decode("utf-8"))
        except (ValueError, RecursionError) as err:
            raise Problem(400, "Не удалось прочитать JSON.") from err
        if not isinstance(value, dict):
            raise Problem(400, "Нужен объект JSON.")
        return value

    def dispatch(self):
        if self.headers.get("Host") != self.server.origin[7:]:
            raise Problem(403, "Откройте локальный адрес из консоли.")
        if self.headers.get("Origin", self.server.origin) != self.server.origin:
            raise Problem(403, "Запрос из другого приложения отклонён.")
        parts = urlsplit(self.path)
        path = parts.path
        if self.command == "GET" and path in ("/", "/index.html"):
            self.send(200, (BASE / "index.html").read_bytes(), "text/html")
            return
        if path == "/favicon.ico":
            self.send(204, b"")
            return
        with connect(self.server.database) as db:
            if self.command == "GET":
                query = parse_qs(parts.query).get("q", [""])[0].strip()
                if len(query) > 65:
                    raise Problem(400, "Введите не более 65 символов.")
                if path == "/api/readers":
                    return self.send(200, catalog.readers(db, query))
                if path == "/api/books":
                    return self.send(200, catalog.books(db, query))
                if path == "/api/loans":
                    return self.send(200, reports.history(db))
                if path == "/api/overdue":
                    return self.send(200, reports.overdue(db))
            elif self.command == "POST":
                data = self.form()
                if path == "/api/loans":
                    return self.send(201, circulation.issue(db, data))
                route = re.fullmatch(r"/api/loans/([1-9][0-9]{0,17})/return", path)
                if route:
                    if data:
                        raise Problem(400, "Для возврата достаточно номера выдачи.")
                    return self.send(200, circulation.accept_return(db, int(route[1])))
                if path == "/api/reset" and data.get("confirm") is True:
                    return self.send(200, reset(db))
        raise Problem(404, "Нет такого раздела.")

    def do_GET(self):
        try:
            self.dispatch()
        except Problem as exc:
            self.send(exc.status, {"error": str(exc)})
        except (ConnectionError, TimeoutError):
            return
        except sqlite3.OperationalError as exc:
            print("SQLite", exc, file=sys.stderr)
            self.send(503, {"error": "База недоступна. Перед повтором сверьтесь с журналом."})
        except (sqlite3.Error, ValueError, OSError) as exc:
            print("Ошибка", exc, file=sys.stderr)
            self.send(500, {"error": "Ошибка данных. Проверьте журнал и консоль."})

    do_POST = do_GET


def main():
    parser = argparse.ArgumentParser(description="Запустить LibApp на этом компьютере.")
    parser.add_argument("--port", type=int, default=8765, help="Локальный порт, 0 для автоматического выбора")
    parser.add_argument("--no-browser", action="store_true", help="Не открывать окно браузера")
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("Допустим порт от 0 до 65535.")
    with LocalServer(port=args.port) as httpd:
        print("LibApp · " + httpd.origin + "/")
        print("Рабочая дата 18.12.2026. Чтобы остановить сервер, нажмите Ctrl+C.")
        if not args.no_browser:
            webbrowser.open(httpd.origin + "/")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("Сервер остановлен.")


if __name__ == "__main__":
    main()
