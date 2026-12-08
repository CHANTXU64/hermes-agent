"""Auxiliary capacity 5xx (503/529) reaches the task's configured fallback_chain.

A relay such as Sub2API answers 503 "Service temporarily unavailable" when every
account behind a model is cooling down after an upstream 429. After the bounded
same-provider transient retries are spent, the auxiliary ladder must hand the
request to ``auxiliary.<task>.fallback_chain`` instead of raising. Only the
capacity statuses 503 and 529 qualify; 500/502/504 keep the existing behavior
(retry, then raise) by the user's explicit decision.
"""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading

import pytest
import hermes_yaml as yaml

import agent.auxiliary_client as aux
# Load the HTTP bootstrap at collection time: its one-time payload-manifest probe
# reads <checkout>/../manifest.json, which is the real home when the checkout lives
# inside HERMES_HOME (the default install layout) and would trip the home-IO guard.
import agent.process_bootstrap

PRIMARY_MODEL = "primary-fast"
FALLBACK_MODEL = "fallback-steady"


@pytest.fixture
def relay(monkeypatch):
    """Local OpenAI-compatible relay: the primary model fails with ``state['status']``,
    the fallback model answers. Records every requested model."""
    aux.shutdown_cached_clients()
    aux._reset_aux_unhealthy_cache()
    monkeypatch.setattr(aux, "_TRANSIENT_RETRY_BACKOFF_BASE", 0.0)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    state = {"status": 503, "message": "Service temporarily unavailable", "seen": []}

    class Handler(BaseHTTPRequestHandler):
        def _send(self, status, payload):
            body = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            model = payload.get("model")
            state["seen"].append(model)
            if model == PRIMARY_MODEL:
                self._send(state["status"], {"error": {"message": state["message"], "type": "api_error"}})
                return
            self._send(200, {
                "id": "chatcmpl-fb", "created": 1, "model": model, "object": "chat.completion",
                "choices": [{"index": 0, "finish_reason": "stop",
                             "message": {"role": "assistant", "content": "fallback answered"}}],
                "usage": {"prompt_tokens": 3, "completion_tokens": 2, "total_tokens": 5},
            })

        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/v1", state
    finally:
        aux.shutdown_cached_clients()
        aux._reset_aux_unhealthy_cache()
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def _write_config(tmp_path, monkeypatch, url, *, with_chain=True):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    monkeypatch.setenv("RELAY_KEY", "relay-test-key")
    task = {"provider": "custom:relay", "model": PRIMARY_MODEL, "timeout": 20}
    if with_chain:
        task["fallback_chain"] = [{"provider": "custom:relay", "model": FALLBACK_MODEL}]
    config = {
        "model": {"provider": "custom:relay", "default": PRIMARY_MODEL},
        "providers": {"relay": {"base_url": url, "key_env": "RELAY_KEY"}},
        "auxiliary": {"approval": task, "transient_retries": 2},
    }
    (tmp_path / "config.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")


def _call():
    return aux.call_llm(task="approval", messages=[{"role": "user", "content": "assess"}], timeout=20)


@pytest.mark.parametrize("status,message", [
    (503, "Service temporarily unavailable"),
    (529, "Overloaded"),
])
def test_capacity_5xx_falls_back_after_same_provider_retries(tmp_path, monkeypatch, relay, status, message):
    url, state = relay
    state.update(status=status, message=message)
    _write_config(tmp_path, monkeypatch, url)

    response = _call()

    assert response.choices[0].message.content == "fallback answered"
    # 1 attempt + 2 transient retries on the primary, then exactly one fallback request.
    assert state["seen"] == [PRIMARY_MODEL] * 3 + [FALLBACK_MODEL]


@pytest.mark.parametrize("status", [500, 502, 504])
def test_other_5xx_keep_raising_without_fallback(tmp_path, monkeypatch, relay, status):
    url, state = relay
    state.update(status=status, message="upstream failure")
    _write_config(tmp_path, monkeypatch, url)

    with pytest.raises(Exception) as excinfo:
        _call()

    assert str(status) in str(excinfo.value)
    assert FALLBACK_MODEL not in state["seen"]


def test_capacity_5xx_without_task_chain_does_not_invent_a_route(tmp_path, monkeypatch, relay):
    """An explicit provider without its own chain may only reach the existing
    main-agent net; with the main model on the same failing route nothing answers."""
    url, state = relay
    _write_config(tmp_path, monkeypatch, url, with_chain=False)

    with pytest.raises(Exception, match="503"):
        _call()

    assert FALLBACK_MODEL not in state["seen"]


def test_capacity_label_is_a_transient_candidate_quarantine():
    """A 503 fallback candidate is held out for seconds, not the long payment hold."""
    from agent.auxiliary_health import (
        _TRANSIENT_CANDIDATE_QUARANTINE_SECONDS, fallback_candidate_quarantine_ttl,
    )

    assert fallback_candidate_quarantine_ttl("provider overloaded") == _TRANSIENT_CANDIDATE_QUARANTINE_SECONDS
