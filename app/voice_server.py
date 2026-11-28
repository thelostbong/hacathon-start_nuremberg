"""Assistant app: a typed chat in the browser. No microphone and no spoken answers.

Run from the project root:  python -m app.voice_server   then open http://127.0.0.1:8765
Uses Claude when ANTHROPIC_API_KEY is set, else Ollama with qwen2.5:7b.
It listens on this computer only.
"""
import json
import sys
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.voice.agent import Agent  # noqa: E402
from src.voice.llm import LLMError, make_llm  # noqa: E402

HOST, PORT = "127.0.0.1", 8765
PAGE = Path(__file__).with_name("voice") / "index.html"
MAX_BODY_BYTES = 64 * 1024


class VoiceApp:
    def __init__(self):
        print("Loading the language model ...")
        self.llm = make_llm()
        try:
            self.llm.warm_up()
        except LLMError as error:
            print(f"Warning: {error}")
        self.agent = Agent(llm=self.llm)
        self.lock = threading.Lock()
        print(f"Language model {self.llm.model}.")

    def reset(self) -> None:
        with self.lock:
            self.agent = Agent(llm=self.llm)

    def answer(self, text: str, language: str | None, timings: dict) -> dict:
        start = time.perf_counter()
        reply = self.agent.reply(text, language)
        timings["agent"] = round(time.perf_counter() - start, 2)
        return {"transcript": text, "answer": reply.text, "language": reply.language,
                "display": reply.display, "awaiting": reply.awaiting}

    def text(self, text: str) -> dict:
        with self.lock:
            start = time.perf_counter()
            timings = {}
            result = self.answer(text, None, timings)
            timings["total"] = round(time.perf_counter() - start, 2)
            return {**result, "timings": timings}


def make_handler(app: VoiceApp):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, status: int, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, data: dict, status: int = HTTPStatus.OK) -> None:
            self._send(status, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json")

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                self._send(HTTPStatus.OK, PAGE.read_bytes(), "text/html; charset=utf-8")
            else:
                self._send(HTTPStatus.NOT_FOUND, b"Not found", "text/plain")

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY_BYTES:
                self._json({"error": "Message too long."}, HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
                return
            body = self.rfile.read(length)
            try:
                if self.path == "/api/text":
                    self._json(app.text(json.loads(body or b"{}").get("text", "")))
                elif self.path == "/api/reset":
                    app.reset()
                    self._json({"ok": True})
                else:
                    self._send(HTTPStatus.NOT_FOUND, b"Not found", "text/plain")
            except Exception as error:  # shown in the page; details are in the terminal
                self.log_error("request failed: %r", error)
                self._json({"error": "Something went wrong. Please try again."},
                           HTTPStatus.INTERNAL_SERVER_ERROR)

        def log_message(self, format, *args):
            pass  # conversations are logged by the agent in logs/voice/

        def log_error(self, format, *args):
            print("Error:", format % args, file=sys.stderr, flush=True)

    return Handler


def main() -> None:
    app = VoiceApp()
    server = ThreadingHTTPServer((HOST, PORT), make_handler(app))
    print(f"Voice app ready: http://{HOST}:{PORT}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
