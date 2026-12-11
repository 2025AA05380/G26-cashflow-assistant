"""M1 integration test: the REAL OpenAI client talks over REAL HTTP to a tiny fake
OpenAI-compatible server (stands in for Ollama). Proves client construction, the
request format, JSON parsing and the fallback path work before using a GPU."""
import dataclasses
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from cashflow.config import Settings
from cashflow.contracts import Intent, SessionState


class _Handler(BaseHTTPRequestHandler):
    reply = '{"intent": "show_forecast"}'
    seen = []

    def do_POST(self):  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        _Handler.seen.append((self.path, body["model"], body["temperature"]))
        out = {"id": "x", "object": "chat.completion", "created": 0, "model": body["model"],
               "choices": [{"index": 0, "finish_reason": "stop",
                            "message": {"role": "assistant", "content": _Handler.reply}}]}
        data = json.dumps(out).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


@pytest.fixture
def server():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    _Handler.seen.clear()
    yield f"http://127.0.0.1:{srv.server_address[1]}/v1"
    srv.shutdown()


def _settings(url):
    return dataclasses.replace(Settings.from_env(), llm_mode="lab", llm_base_url=url,
                               llm_model="qwen2.5:3b", llm_temperature=0.0)


def test_real_client_round_trip(server):
    from cashflow.nlu import build_nlu
    nlu = build_nlu(_settings(server))
    r = nlu.parse("How does my cash look over the next 6 weeks?", SessionState(session_id="t"))
    assert r.source == "llm" and r.intent == Intent.SHOW_FORECAST
    assert r.entities.horizon_weeks == 6               # numbers still come from our normalizer
    assert _Handler.seen[0] == ("/v1/chat/completions", "qwen2.5:3b", 0.0)


def test_unreachable_server_falls_back_to_rules():
    from cashflow.nlu import build_nlu
    nlu = build_nlu(_settings("http://127.0.0.1:9/v1"))  # nothing listens on port 9
    nlu.client = nlu.client.with_options(max_retries=0, timeout=2)
    r = nlu.parse("Can I pay salaries on the 30th?", SessionState(session_id="t"))
    assert r.source == "rules" and r.intent == Intent.CHECK_AFFORDABILITY
