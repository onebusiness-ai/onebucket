"""Tiny HTTP server that stores bucket notification events for the tests.

POST /events   store the JSON body (what the server sends)
GET  /events   return everything stored so far as a JSON list
DELETE /events forget everything
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

EVENTS, LOCK = [], threading.Lock()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _reply(self, code, body=b""):
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_HEAD(self):
        self._reply(200)

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length", "0") or 0))
        try:
            doc = json.loads(raw or b"{}")
        except ValueError:
            doc = {"raw": raw.decode("utf-8", "replace")}
        with LOCK:
            EVENTS.append(doc)
        self._reply(200)

    def do_GET(self):
        with LOCK:
            body = json.dumps(EVENTS).encode()
        self._reply(200, body)

    def do_DELETE(self):
        with LOCK:
            EVENTS.clear()
        self._reply(200)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
