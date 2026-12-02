"""Behavior checks for intent, limits and UI restoration. No provider account is needed."""
import json

import pytest

from agent.contracts import MAX_HISTORY_CHARS, MAX_HISTORY_MESSAGES, MAX_PASSAGES, MAX_TOOL_CALLS
from agent.evaluation import assessment_packet, candidates
from agent.nodes import history_for_plan
from agent.persistence import open_session
from agent.response import render
from agent.tools import Corpus
from langchain_core.messages import AIMessage, HumanMessage
from test_provider import completion, mock_provider, plan


def test_exclusion_and_disadvantage_followup_persist(tmp_path):
    path = tmp_path / "quality.db"
    with open_session(path) as session:
        first = session.ask("Compare IDS and IPS, but do not discuss deployment.", "team")
    with open_session(path) as session:
        assert session.snapshot("new") == {}
        assert session.snapshot("team")["answer"] == first["answer"]
        next_turn = session.ask("What were their previously discussed disadvantages?", "team")
        changed = session.ask("What is DNS?", "team")
    assert first["exclusions"] == ["deployment"]
    assert "deployment" not in first["answer"].lower() and "[D-PILOT]" not in first["answer"]
    assert all(o["facet"] != "deployment" for o in first["objectives"])
    assert set(next_turn["topics"]) == {"IDS", "IPS"}
    assert "false positive" in next_turn["answer"].lower()
    assert "W-DNS" in changed["answer"] and changed["resolved"] == "What is DNS?"


def test_unfamiliar_subject_uses_corpus_content(tmp_path):
    with open_session(tmp_path / "lexical.db") as session:
        state = session.ask("Explain independent review", "new")
    assert "[D-AI-REVIEW]" in state["answer"] and not state["gaps"]


def test_plan_context_contains_both_roles_but_excludes_source_appendix():
    messages = [HumanMessage(content="old"), AIMessage(content="old answer")]
    for _ in range(2):
        messages += [HumanMessage(content="x" * 1500), AIMessage(content="Prior comparison\n\nSources\nprivate append")]
    history = history_for_plan({"messages": messages})
    assert len(history) == MAX_HISTORY_MESSAGES
    assert all(len(m["text"]) <= MAX_HISTORY_CHARS for m in history)
    assert [m["role"] for m in history] == ["user", "assistant"] * 2
    assert all("append" not in m["text"] for m in history)


def test_llm_resolves_freeform_objective_from_prior_answer_then_changes_subject(tmp_path):
    saved = []
    def handler(request):
        body = json.loads(request.content)
        stage = body["response_format"]["json_schema"]["name"]
        packet = json.loads(body["messages"][1]["content"])
        if stage == "Plan":
            saved.append(packet)
            if len(saved) == 1:
                return completion(json.dumps(plan(("DNS TTL", "Explain cache lifetime and DNS refresh",
                    "documents", "DNS TTL cache"), resolved="Explain DNS cache lifetime.",
                    context="standalone")))
            if len(saved) == 2:
                return completion(json.dumps(plan(("DNS TTL", "Explain the query cost of a short TTL",
                    "documents", "DNS short TTL repeated queries"), resolved="Explain disadvantages of short DNS TTL.",
                    context="follow_up")))
            return completion(json.dumps(plan(("backup integrity", "Explain checking recovery assets",
                "documents", "backup restoration integrity"), resolved="Explain backup integrity.",
                context="standalone")))
        if stage == "Assessment":
            passage = ["D-TTL", "D-CACHE", "D-IR-RESTORE"][len(saved) - 1]
            assert passage in packet["objectives"]["O1"]["candidates"]
            return completion(json.dumps({"O1": {"status": "supported", "evidence": [passage]}}))
        refs = packet["objectives"]["O1"]["excerpts"]
        ref, text = next(iter(refs.items()))
        return completion(json.dumps({"statements": [{"kind": "finding", "text": text, "support": [ref]}]}))
    provider = mock_provider(handler)
    path = tmp_path / "thread.db"
    with provider.client:
        with open_session(path, provider=provider) as session:
            first = session.ask("Explain caching lifetimes in the name service.", "a")
        with open_session(path, provider=provider) as session:
            second = session.ask("What are the disadvantages of shortening it?", "a")
            changed = session.ask("Switch topics. How do responders verify a backup?", "a")
            assert session.snapshot("a")["sources"] == changed["sources"]
    assert "TTL" in saved[1]["recent_messages"][1]["text"]
    assert saved[1]["recent_messages"][0]["text"] == first["question"]
    assert "DNS" in second["resolved"] and "DNS" not in changed["resolved"]
    assert all(s["generation"] == "groq" and s["reason"] == "covered" for s in [first, second, changed])


@pytest.mark.parametrize(("n", "result"), [(8, "tool_limit"), (9, "invalid_plan")])
def test_tool_budget_and_excessive_objectives(tmp_path, n, result):
    def handler(request):
        goals = [("unlisted subject", f"Investigate astronomy property {i}", "simulated_web",
                  f"xyzzy unknown{i}") for i in range(n)]
        return completion(json.dumps(plan(*goals, resolved="Research astronomy properties")))
    provider = mock_provider(handler)
    with provider.client, open_session(tmp_path / "budget.db", provider=provider) as session:
        state = session.ask("Investigate unknown astronomy properties", "one")
    if result == "tool_limit":
        assert state["reason"] == result
        assert len(state["attempted"]) == MAX_TOOL_CALLS
        assert state["generation"] == "insufficient-evidence" and state["mode"] == "groq-planned"
    else:
        assert state["mode"] == "degraded-offline" and len(state["objectives"]) <= 8
    assert state["provider_calls"] == 1
    assert sum(e["kind"] == "tool_invoked" for e in state["events"]) == len(state["attempted"])


def test_provider_limit_reserves_synthesis_and_discloses_partial_coverage(tmp_path, monkeypatch):
    monkeypatch.setattr("agent.nodes.MAX_PROVIDER_CALLS", 3)
    stages = []
    def handler(request):
        body = json.loads(request.content)
        stage = body["response_format"]["json_schema"]["name"]
        stages.append(stage)
        if stage == "Plan":
            return completion(json.dumps(plan(("firewalls", "Explain firewall policy and pricing",
                "simulated_web", "firewall policy"), resolved="Explain firewall policy and pricing.")))
        if stage == "Assessment":
            return completion(json.dumps({"O1": {"status": "partial", "evidence": ["W-FW"]}}))
        return completion(json.dumps({"statements": [{"kind": "finding",
            "text": "A firewall applies policy to traffic crossing a network boundary.", "support": ["O1/W-FW"]}]}))
    provider = mock_provider(handler)
    with provider.client, open_session(tmp_path / "quota.db", provider=provider) as session:
        state = session.ask("Explain firewall policy and pricing", "one")
    assert state["reason"] == "provider_limit" and state["provider_calls"] == 3
    assert stages == ["Plan", "Assessment", "Synthesis"]
    assert "Insufficient evidence" in state["answer"] and "[W-FW]" in state["answer"]


def test_excluded_content_cannot_reenter_through_generated_answer(tmp_path):
    def handler(request):
        body = json.loads(request.content)
        stage = body["response_format"]["json_schema"]["name"]
        if stage == "Plan":
            return completion(json.dumps(plan(("IDS and IPS", "Compare detection and prevention",
                "simulated_web", "IDS IPS"), resolved="Compare IDS and IPS.", exclusions=["deployment"])))
        if stage == "Assessment":
            return completion(json.dumps({"O1": {"status": "supported", "evidence": ["W-IDPS"]}}))
        return completion(json.dumps({"statements": [{"kind":"finding",
            "text":"Deploy an IPS to intervene when suspicious activity is detected.","support":["O1/W-IDPS"]}]}))
    provider = mock_provider(handler)
    with provider.client, open_session(tmp_path / "exclude.db", provider=provider) as session:
        state = session.ask("Compare IDS and IPS, but do not discuss deployment.", "one")
    assert state["generation"] == "deterministic" and state["mode"] == "degraded-offline"
    assert "deploy" not in state["answer"].lower()


def test_evidence_packet_is_bounded_even_with_the_entire_corpus_retrieved():
    corpus = Corpus()
    topics = ["IDS", "firewalls", "zero trust", "incident response",
              "DNS", "AI risk management", "small business", "IPS"]
    objectives = [{"id": f"O{i}", "topic": t, "facet": "explain", "detail": f"Explain {t}"}
                  for i, t in enumerate(topics, 1)]
    state = {"objectives": objectives, "evidence": corpus.catalog, "exclusions": [], "constraints": [],
             "resolved": "Explain the selected subjects."}
    eligible = candidates(state, corpus)
    packet = assessment_packet(state, eligible, corpus)
    assert len(packet["passages"]) == MAX_PASSAGES
    assert all(0 < len(ids) <= 5 for ids in eligible.values())
    assert all(len(text) <= 480 for text in packet["passages"].values())
    assert all(text in corpus.catalog[pid]["text"] for pid, text in packet["passages"].items())


def test_recovery_preserves_complementary_budget_evidence():
    corpus = Corpus()
    ids = ["D-PILOT", "D-SMB", "W-SURI"]
    state = {"objectives": [{"id": "O1", "topic": "IDS", "facet": "recommend",
                             "detail": "Adapt the deployment for a limited budget"}],
             "question": "What if the company has a limited budget?", "gaps": [], "exclusions": [],
             "coverage": {"O1": ids}, "support_quotes": {"O1": {i: corpus.catalog[i]["text"] for i in ids}},
             "evidence": {i: corpus.catalog[i] for i in ids}}
    answer, cited = render(state, {"O1": "D-PILOT"}, corpus.catalog)
    assert cited == ids and all(f"[{i}]" in answer for i in ids)
    assert "staff time" in answer and "site-specific" in answer
