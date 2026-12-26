"""A local web client. Standard library only, bound to loopback by default."""

from __future__ import annotations

import json
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files

from .dialog import ASK, Session
from .speech import Recognizer, SpeechUnavailable
from .store import Store

MAX_BODY = 10 * 1024 * 1024
MAX_SESSIONS = 500


class App:
    def __init__(self, store: Store, model: str = "base"):
        self.store, self.recognizer = store, Recognizer(model)
        self.sessions: dict[str, Session] = {}
        self.lock = threading.Lock()

    def start(self) -> dict:
        with self.lock:
            while len(self.sessions) >= MAX_SESSIONS:
                self.sessions.pop(next(iter(self.sessions)))
            key = uuid.uuid4().hex
            self.sessions[key] = Session(self.store, asked="intent")
        return {"session": key, "text": ASK["intent"], "state": self.state(self.sessions[key])}

    def hear(self, key: str, text: str) -> dict:
        session = self.sessions.get(key)
        if session is None:
            raise KeyError("unknown session")
        with self.lock:
            reply = session.hear(text)
        return {
            "heard": text,
            "text": reply.text,
            "done": reply.done,
            "action": reply.action,
            "state": self.state(session),
        }

    @staticmethod
    def state(session: Session) -> dict:
        slots = session.slots
        minutes = slots.get("time")
        return {
            "intent": session.intent,
            "doctor": slots.get("doctor"),
            "day": slots["day"].strftime("%a %d %b") if "day" in slots else None,
            "time": f"{minutes // 60:02}:{minutes % 60:02}" if minutes is not None else None,
            "phone": slots.get("phone"),
            "waiting_for_yes": session.proposal is not None and not session.done,
            "done": session.done,
        }


def make_server(app: App, host: str = "127.0.0.1", port: int = 8010) -> ThreadingHTTPServer:
    page = files("pakka_voice").joinpath("page.html").read_bytes()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, status: int, body: bytes, kind: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _json(self, payload: dict, status: int = 200) -> None:
            self._send(status, json.dumps(payload).encode(), "application/json")

        def do_GET(self):
            if self.path == "/":
                self._send(200, page, "text/html; charset=utf-8")
            elif self.path == "/api/actions":
                self._json({"actions": app.store.actions()})
            else:
                self._json({"error": "not found"}, 404)

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                self.close_connection = True
                return self._json({"error": "body too large"}, 413)
            raw = self.rfile.read(length)
            try:
                if self.path == "/api/start":
                    return self._json(app.start())
                if self.path == "/api/say":
                    body = json.loads(raw)
                    return self._json(app.hear(body["session"], str(body["text"])[:500]))
                if self.path.startswith("/api/audio/"):
                    text = app.recognizer.transcribe(raw)
                    return self._json(app.hear(self.path.rsplit("/", 1)[-1], text))
            except SpeechUnavailable as error:
                return self._json({"error": str(error)}, 501)
            except (KeyError, ValueError, TypeError) as error:
                return self._json({"error": f"bad request: {error}"}, 400)
            return self._json({"error": "not found"}, 404)

    return ThreadingHTTPServer((host, port), Handler)
