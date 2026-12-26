"""A managed worker's clarify wait honours the profile's clarify timeout (<= 0 = unlimited)."""
import threading
import time

import pytest


class _Channel:
    def __init__(self):
        self.sent = []

    def send(self, kind, **payload):
        self.sent.append(kind)


def _controls():
    from agent import managed_worker as worker
    controls = worker.WorkerControls.__new__(worker.WorkerControls)  # no stdin reader thread
    controls.channel, controls.route, controls.agent = _Channel(), 'route', None
    controls.stopped, controls.lock, controls.clarifications = threading.Event(), threading.Lock(), {}
    return controls


def _config(tmp_path, monkeypatch, body):
    (tmp_path / 'config.yaml').write_text(body, encoding='utf-8')
    monkeypatch.setenv('HERMES_HOME', str(tmp_path))


def test_worker_clarify_displays_recommendation_only_on_owner_card():
    import io
    import json
    from types import SimpleNamespace
    from unittest.mock import Mock

    from agent.managed_worker import encode_frame
    from gateway.session_managed_worker import _prompt_frame
    from gateway.session_pending_controls import PendingControls
    from tools.clarify_tool import clarify_tool

    controls = _controls()
    controls.finish = threading.Event()
    owner = PendingControls(SimpleNamespace(lock=threading.RLock(), publish=Mock()))
    authority = SimpleNamespace(sessions={'s': SimpleNamespace(controls=owner)}, register_clarify=owner.register_clarify)
    shown = []

    def respond(kind, prompt_id, value):
        frame = {'type': kind, 'prompt_id': prompt_id, 'value': value}
        controls._read_controls(io.BytesIO(encode_frame(frame) + encode_frame({'type': 'finish'})))

    def send(kind, **payload):
        if kind == 'prompt_settled':
            return
        ref = SimpleNamespace(session_id='s')
        _prompt_frame(authority, ref, {'generation': 1}, SimpleNamespace(respond=respond), {'type': kind, **payload})
        prompt, = owner.snapshot('s', 1)
        shown.append(prompt['choices'])
        owner.respond('s', 1, prompt['prompt_id'], {'answer': prompt['choices'][0]}, kind='clarify')

    controls.channel.send = send
    questions = [{'question': 'Pick', 'choices': ['red', 'blue']}, {'question': 'Only', 'choices': ['one']}]
    result = json.loads(clarify_tool(questions, callback=controls.clarify))
    assert shown == [['red (Recommended)', 'blue'], ['one']], result
    first, second = result['responses']
    assert first['choices_offered'] == ['red', 'blue'] and first['user_response'] == 'red'
    assert second['user_response'] == 'one'


def test_unanswered_clarify_times_out_at_the_configured_value(tmp_path, monkeypatch):
    _config(tmp_path, monkeypatch, 'agent:\n  clarify_timeout: 1\n')
    controls, result = _controls(), []
    asker = threading.Thread(target=lambda: result.append(controls._ask('q?', [], False)), daemon=True)
    started = time.monotonic()
    asker.start()
    asker.join(10)
    assert not asker.is_alive(), 'the worker held the clarify past the configured 1 s timeout'
    assert result == [None] and time.monotonic() - started < 10
    assert controls.channel.sent == ['clarify', 'prompt_settled']


@pytest.mark.parametrize('body', ['agent:\n  clarify_timeout: 0\n', 'clarify:\n  timeout: -1\n'])
def test_nonpositive_clarify_timeout_waits_unbounded(tmp_path, monkeypatch, body):
    from agent import managed_worker as worker
    _config(tmp_path, monkeypatch, body)
    waits = []

    class _Event(threading.Event):
        def wait(self, timeout=None):
            waits.append(timeout)
            return True

    monkeypatch.setattr(worker.threading, 'Event', _Event)
    assert _controls()._ask('q?', [], False) is None
    assert waits == [None]
