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


def plan(*goals, resolved="What is a firewall?", context="standalone", exclusions=None):
    return {"resolved_question": resolved, "context": context, "constraints": [],
            "exclusions": exclusions or [], "objectives": [
                {"subject": subject, "objective": need, "intent": "explain", "tool": tool, "query": query}
                for subject, need, tool, query in goals]}


FIREWALL = ("firewalls", "Explain what firewall policy controls", "simulated_web", "firewall policy")


def completion(content):
    return httpx.Response(200, json={"id": "mock", "created": 1, "model": "test-model",
        "object": "chat.completion", "choices": [{"index": 0, "finish_reason": "stop",
        "message": {"role": "assistant", "content": content}}]})


def test_provider_sends_plan_to_official_completion_url(monkeypatch):
    monkeypatch.setenv("GROQ_BASE_URL", "https://override.invalid")
    sent = []

    def transport(request):
        sent.append((request.method, str(request.url)))
        return completion(json.dumps(plan(FIREWALL)))

    provider = mock_provider(transport)
    with provider.client:
        provider.plan("What is a firewall?", [])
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
    ("invalid", "malformed"), ("incomplete", "omitted"), ("wrong_id", "malformed"), ("duplicate", "duplicated"),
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
            return completion(json.dumps(plan()))
        if failure == "wrong_id":
            payload = plan(FIREWALL)
            payload["objectives"][0]["id"] = "invented"
            return completion(json.dumps(payload))
        if failure == "duplicate":
            return completion(json.dumps(plan(FIREWALL, FIREWALL)))
        if failure == "bad_tool":
            return completion(json.dumps(plan(("firewalls", "Firewall role", "shell", "private diagnostic"))))
        return completion("private diagnostic")
    provider = mock_provider(transport)
    with provider.client, open_session(tmp_path / "mock.db", provider=provider) as session:
        state = session.ask("What is a firewall?", "smoke")
    assert len(attempts) == 1 and state["mode"] == "degraded-offline"
    assert reason in state["errors"][0] and "private diagnostic" not in str(state)
    assert "[W-FW]" in state["answer"]




@pytest.mark.parametrize(("problem", "expected"), [
    ("", "groq"), ("wrong_objective", "degraded-offline"), ("unknown_id", "degraded-offline"),
    ("url", "degraded-offline"), ("quantity", "degraded-offline"), ("unrelated", "degraded-offline"),
    ("forged_excerpt", "degraded-offline"), ("timeout", "degraded-offline"),
    ("omitted", "degraded-offline"), ("uncited_technology", "degraded-offline"),
])
def test_synthesis_and_per_objective_grounding(tmp_path, problem, expected):
    stages = []
    def transport(request):
        body = json.loads(request.content)
        stage = body["response_format"]["json_schema"]["name"]
        stages.append(stage)
        assert body["response_format"]["json_schema"]["strict"] and "tools" not in body
        packet = json.loads(body["messages"][1]["content"])
        if stage == "Plan":
            return completion(json.dumps(plan(
                FIREWALL, ("zero trust", "Explain resource access in zero trust", "simulated_web", "zero trust"),
                resolved="Compare firewall policy with zero trust.")))
        if stage == "Assessment":
            judgments = {}
            for key, pid in [("O1", "W-FW"), ("O2", "W-ZT")]:
                choices = body["response_format"]["json_schema"]["schema"]["properties"][key]
                assert pid in choices["properties"]["evidence"]["items"]["enum"]
                judgments[key] = {"status": "supported",
                                  "evidence": [pid if problem != "forged_excerpt" else "UNKNOWN"]}
            return completion(json.dumps(judgments))
        if problem == "timeout":
            raise httpx.ReadTimeout("private diagnostic", request=request)
        claim = "Firewall policy controls traffic across a boundary, while zero trust focuses on individual resources."
        refs = ["O1/W-FW", "O2/W-ZT"]
        if problem == "wrong_objective":
            refs[0] = "O1/W-ZT"
        elif problem == "unknown_id":
            refs[0] = "O1/W-UNKNOWN"
        elif problem == "omitted":
            refs.pop()
        elif problem == "url":
            claim += " See https://invented.invalid."
        elif problem == "quantity":
            claim += " This reduces incidents by 95%."
        elif problem == "unrelated":
            claim = "Bananas ripen in warm sunlight."
        elif problem == "uncited_technology":
            claim += " Suricata enforces that policy."
        return completion(json.dumps({"statements": [{"kind": "interpretation", "text": claim, "support": refs}]}))
    provider = mock_provider(transport)
    with provider.client, open_session(tmp_path / "answer.db", provider=provider) as session:
        state = session.ask("Compare firewall policy with zero trust.", "one")
    assert state["mode"] == expected and state["provider_calls"] == len(stages)
    assert len(stages) == (2 if problem == "forged_excerpt" else 3)
    assert "W-FW" in state["answer"] and "W-ZT" in state["answer"]
    assert "invented.invalid" not in state["answer"] and "95%" not in state["answer"]
    if not problem:
        assert "while zero trust focuses" in state["answer"] and state["generation"] == "groq"
        assert state["sources"] and not state["errors"]
    else:
        assert state["errors"] and state["generation"] == "deterministic"
