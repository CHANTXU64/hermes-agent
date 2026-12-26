"""Codex routing contract at the real Responses transport builder."""
from types import SimpleNamespace

import pytest

from agent.transports.codex import ResponsesApiTransport


@pytest.mark.parametrize(('overrides', 'expected'), [
    ({}, 'gateway-logical'),
    ({'prompt_cache_key': 'top', 'extra_body': {'prompt_cache_key': 'nested', 'keep': 1}}, 'top'),
    ({'prompt_cache_key': 23, 'extra_body': {'prompt_cache_key': 'nested'}}, 'nested'),
    ({'extra_body': {'prompt_cache_key': 'nested'}}, 'nested'),
    ({'prompt_cache_key': ' '}, 'gateway-logical'),
])
def test_consumer_codex_routing_uses_one_effective_key(overrides, expected):
    result = ResponsesApiTransport().build_kwargs(
        model='gpt-5.4', messages=[{'role': 'user', 'content': 'go'}], tools=[],
        base_url='https://chatgpt.com/backend-api/codex', is_codex_backend=True,
        session_id='physical-session', fork_cache_scope='gateway-logical',
        request_overrides={**overrides, 'extra_headers': {'Session-ID': 'obsolete'}},
    )
    assert result['prompt_cache_key'] == expected
    assert 'prompt_cache_key' not in result.get('extra_body', {})
    assert result['extra_headers'] == {
        'session_id': 'physical-session', 'thread-id': expected, 'x-client-request-id': expected,
    }


@pytest.mark.parametrize(('lineage', 'expected'), [(['root', 'rotated'], 'root'), (['rotated'], None)])
def test_cache_scope_compression_lineage_not_session_parent(lineage, expected):
    from fork_features.prompt_cache_routing import resolve_codex_prompt_cache_scope

    db = SimpleNamespace(get_compression_lineage=lambda sid: lineage)
    agent = SimpleNamespace(_session_db=db)
    assert resolve_codex_prompt_cache_scope(agent, 'rotated') == expected


def test_gateway_scope_respects_new_generation_and_explicit_branch():
    from fork_features.prompt_cache_routing import resolve_codex_prompt_cache_scope

    db = SimpleNamespace(
        get_compression_lineage=lambda sid: [sid],
        declared_scope_identity=lambda sid: (sid == 'branch', 'telegram'),
        latest_conversation_boundary=lambda *_: None,
    )
    agent = SimpleNamespace(_gateway_session_key='room', _session_db=db, session_id='before')
    before = resolve_codex_prompt_cache_scope(agent, 'before')
    assert before and before != 'room'
    agent.session_id = 'rotated'
    assert resolve_codex_prompt_cache_scope(agent, 'rotated') == before
    db.latest_conversation_boundary = lambda *_: 12
    agent.session_id = 'new'
    assert resolve_codex_prompt_cache_scope(agent, 'new') != before
    agent.session_id = 'branch'
    assert resolve_codex_prompt_cache_scope(agent, 'branch') is None
