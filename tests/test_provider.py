import json
from functools import partial
from unittest.mock import patch

import httpx
import pytest
from groq import Groq

from agent.llm import GroqProvider
from agent.persistence import open_session


def mock_provider(handler):
    # Keep the application constructor and SDK URL resolution in the test path.
    http = httpx.Client(transport=httpx.MockTransport(handler))
    with patch("agent.llm.Groq", partial(Groq, http_client=http)):
        return GroqProvider("unused-local-test-token", "test-model")


def completion(content):
    return httpx.Response(200, json={"id": "mock", "created": 1, "model": "test-model",
        "object": "chat.completion", "choices": [{"index": 0, "finish_reason": "stop",
        "message": {"role": "assistant", "content": content}}]})


def test_provider_sends_plan_to_official_completion_url(monkeypatch):
    monkeypatch.setenv("GROQ_BASE_URL", "https://override.invalid")
    sent = []

    def transport(request):
        sent.append((request.method, str(request.url)))
        return completion(json.dumps({"searches": [
            {"objective": "O1", "tool": "simulated_web", "query": "firewall policy"}]}))

    provider = mock_provider(transport)
    with provider.client:
        provider.plan("What is a firewall?", [
            {"id": "O1", "topic": "firewalls", "facet": "overview", "detail": ""}])
    assert sent == [("POST", "https://api.groq.com/openai/v1/chat/completions")]


def test_missing_credentials_never_requires_network(tmp_path, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr("agent.llm.ROOT", tmp_path)
    with open_session(tmp_path / "missing.db", groq=True) as session:
        state = session.ask("What is a firewall?", "smoke")
    assert state["mode"] == "degraded-offline" and "credentials are missing" in state["errors"][0]
    assert "[W-FW]" in state["answer"]


@pytest.mark.parametrize(("failure", "reason"), [
    ("timeout", "timed out"), ("network", "connection failed"),
    (429, "rate limit"), (401, "HTTP 401"), (503, "HTTP 503"),
    ("invalid", "malformed"), ("incomplete", "omitted"), ("wrong_id", "omitted"),
    ("bad_tool", "malformed"),
])
def test_sdk_failures_degrade_without_echoing_payload(tmp_path, failure, reason):
    attempts = []
    def transport(request):
        attempts.append(request.url.path)
        if failure == "timeout":
            raise httpx.ReadTimeout("private diagnostic", request=request)
        if failure == "network":
            raise httpx.ConnectError("private diagnostic", request=request)
        if isinstance(failure, int):
            return httpx.Response(failure, json={"error": {"message": "private diagnostic"}})
        if failure == "incomplete":
            return completion('{"searches":[]}')
        if failure == "wrong_id":
            return completion('{"searches":[{"objective":"firewalls","tool":"simulated_web","query":"firewall"}]}')
        if failure == "bad_tool":
            return completion('{"searches":[{"objective":"O1","tool":"shell","query":"private diagnostic"}]}')
        return completion("private diagnostic")
    provider = mock_provider(transport)
    with provider.client, open_session(tmp_path / "mock.db", provider=provider) as session:
        state = session.ask("What is a firewall?", "smoke")
    assert len(attempts) == 1 and state["mode"] == "degraded-offline"
    assert reason in state["errors"][0] and "private diagnostic" not in str(state)
    assert "[W-FW]" in state["answer"]


@pytest.mark.parametrize("citation", ["W-IDPS", "W-ZT", "https://invented.invalid"])
def test_structured_sdk_routing_and_untrusted_citation_selection(tmp_path, citation):
    requests = []
    def transport(request):
        payload = json.loads(request.content)
        requests.append(payload)
        assert payload["response_format"]["json_schema"]["strict"] is True and "tools" not in payload
        if len(requests) == 1:
            return completion(json.dumps({"searches": [
                {"objective": "O1", "tool": "simulated_web", "query": "IDS network intrusion detection"},
                {"objective": "O2", "tool": "documents", "query": "IDS passive advantages"}]}))
        return completion(json.dumps({"choices": [
            {"objective": "O1", "citation": citation}, {"objective": "O2", "citation": "D-PASSIVE"}]}))
    provider = mock_provider(transport)
    with provider.client, open_session(tmp_path / "select.db", provider=provider) as session:
        state = session.ask("Define IDS and explain its advantages", "smoke")
    assert state["attempted"][0]["query"] == "IDS network intrusion detection"
    assert len(requests) == 2
    assert state["mode"] == ("groq" if citation == "W-IDPS" else "degraded-offline")
    assert "invented.invalid" not in state["answer"] and "[W-IDPS]" in state["answer"]
