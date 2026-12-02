"""Exercise real Streamlit reruns against temporary SQLite checkpoints without network access."""
import sqlite3
from pathlib import Path

import dotenv
import pytest
from streamlit.testing.v1 import AppTest

from agent import llm, persistence
from agent.tools import Corpus
from ui.presentation import answer_html, cited_records, recovery

APP = Path(__file__).resolve().parents[1] / "streamlit_app.py"


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / "conversation.sqlite"
    monkeypatch.setenv("RESEARCHFLOW_UI_DATABASE", str(path))
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr(dotenv, "dotenv_values", lambda *a, **kw: {})
    monkeypatch.setattr(llm, "dotenv_values", dotenv.dotenv_values)

    def forbidden(*args, **kwargs):
        pytest.fail("Frontend tests must never contact Groq.")

    monkeypatch.setattr(llm.GroqProvider, "_request", forbidden)
    return path


def page(thread=None):
    app = AppTest.from_file(str(APP), default_timeout=20)
    if thread:
        app.query_params["thread"] = thread
    return app.run()


def checkpoint(db, thread):
    with persistence.open_session(db) as session:
        return session.snapshot(thread)


def markup(app):
    assert not app.exception
    return "\n".join(el.value for el in app.html if "<style>" not in el.value)


def labels(app):
    return [el.label for el in app.expander]


def test_example_followup_restore_and_rerun(db, monkeypatch):
    original = persistence.Session.ask
    invocations = []

    def count(session, question, thread):
        invocations.append((thread, question))
        return original(session, question, thread)

    monkeypatch.setattr(persistence.Session, "ask", count)
    app = page()
    thread = app.session_state.thread
    assert app.query_params["thread"] == thread
    assert "What would you like" in markup(app) and not invocations
    app.button(key="ask_Network security").click().run()
    assert "Offline · deterministic" in markup(app)
    assert "Simulated Web Search" in markup(app) and "→ Responder" in markup(app)
    assert 'class="rf-cite">[W-IDPS]' in markup(app)
    assert 'href="https://csrc.nist.gov/' in markup(app)
    app.chat_input[0].set_value("What if the company has a limited budget?").run()
    assert "Recommendations derived from the evidence" in markup(app)
    assert "Earlier messages (2)" in labels(app)
    assert labels(app).count("Research activity") == 1
    assert markup(app).count('class="rf-source"') == 2
    state = checkpoint(db, thread)
    assert "IDS" in state["resolved"] and len(state["messages"]) == 4
    app.checkbox[0].check().run()
    assert "tool_invoked" in app.text[-1].value
    app.radio[0].set_value("Groq").run()
    assert "Offline · deterministic" in markup(app)
    restored = page(thread)
    assert "W-SURI" in markup(restored) and "D-SMB" in markup(restored)
    assert len(invocations) == 2 and {x[0] for x in invocations} == {thread}


def test_new_conversation_and_resume_control(db):
    app = page()
    first = app.session_state.thread
    app.chat_input[0].set_value("What is a firewall?").run()
    app.button(key="new").click().run()
    second = app.session_state.thread
    assert first != second and not checkpoint(db, second)
    assert "What would you like" in markup(app)
    app.chat_input[0].set_value("What is the orbital period of Kepler-452b?").run()
    assert "Insufficient evidence" in markup(app)
    assert "Cited passages (0)" in labels(app)
    assert "Incomplete" in markup(app) and not checkpoint(db, second)["sources"]
    app.text_input[0].set_value("unknown-thread")
    next(b for b in app.button if b.label == "Resume").click().run()
    assert app.session_state.thread == second and app.warning
    app.text_input[0].set_value(first)
    next(b for b in app.button if b.label == "Resume").click().run()
    assert app.query_params["thread"] == first and "firewall" in markup(app).lower()
    assert "Kepler" not in markup(app)


def test_missing_credential_and_degraded_mode(db):
    app = page()
    app.radio[0].set_value("Groq").run()
    assert any("credential missing" in c.value for c in app.caption)
    app.chat_input[0].set_value("What is a firewall?").run()
    assert "Offline fallback" in markup(app)
    assert any("credentials are missing" in w.value for w in app.warning)
    assert checkpoint(db, app.session_state.thread)["provider_calls"] == 0


def test_multiround_research_activity_uses_executed_queries(db):
    app = page()
    question = "Compare IDS and IPS, explain their advantages, and recommend a deployment strategy for a small enterprise."
    app.chat_input[0].set_value(question).run()
    html = markup(app)
    assert "Document Retrieval" in html and "Simulated Web Search" in html
    assert "→ Researcher" in html and "→ Responder" in html
    assert "Round 2 · Document Retrieval · IDS advantages" in html
    assert "2 rounds · 4 retrieval calls · 0 provider calls" in app.caption[0].value


def test_planned_gap_and_long_history_without_metadata_leak(db, monkeypatch):
    messages = []
    for i in range(6):
        messages.extend([{"role": "user", "content": f"Earlier question {i}"},
                         {"role": "assistant", "content": f"Earlier answer {i}"}])
    messages.extend([{"role": "user", "content": "Out of scope"},
                     {"role": "assistant", "content": "Uncertainty\nInsufficient evidence."}])
    monkeypatch.setattr(persistence.Session, "snapshot", lambda self, thread: {
        "messages": messages, "mode": "groq-planned", "sources": [],
        "question": messages[-2]["content"], "answer": messages[-1]["content"],
    })
    app = page("archive")
    assert "Groq plan · local evidence-gap response" in markup(app)
    assert "Earlier answer 5" in markup(app) and "Earlier answer 0" not in markup(app)
    app.number_input[0].set_value(2).run()
    assert "Earlier answer 0" in markup(app) and "Earlier answer 5" not in markup(app)
    assert markup(app).count("Groq plan · local evidence-gap response") == 1


def test_locked_turn_keeps_answer_and_hides_exception(db):
    app = page("test-lock")
    app.chat_input[0].set_value("What is a firewall?").run()
    lock_path = db.with_name(db.name + ".turns.db")
    with sqlite3.connect(lock_path) as locker:
        locker.execute("BEGIN IMMEDIATE")
        app.chat_input[0].set_value("What are its advantages?").run()
    assert "Another research turn" in app.error[0].value
    assert str(db) not in app.error[0].value
    assert "Offline · deterministic" in markup(app)
    assert len(checkpoint(db, "test-lock")["messages"]) == 2


@pytest.mark.parametrize("question", ["   ", "x" * 2001, "gsk_" + "x" * 25])
def test_invalid_input_never_persists(db, question):
    app = page("validate-input")
    app.chat_input[0].set_value(question).run()
    assert app.warning and not app.exception
    assert not checkpoint(db, "validate-input")


def test_invalid_url_and_old_messages_without_turn_metadata(db, monkeypatch):
    app = page("bad/id")
    assert app.warning and app.session_state.thread != "bad/id"
    monkeypatch.setattr(persistence.Session, "snapshot", lambda self, thread: {
        "messages": [{"role": "user", "content": "A past question"},
                     {"role": "assistant", "content": "Sources\n- Old note (https://untrusted.invalid)"}],
        "events": [{"node": "stale", "kind": "old"}]
    })
    old = page("old")
    assert "Old note" in markup(old) and 'href=' not in markup(old)
    assert "Research activity" not in labels(old)


def test_source_links_only_from_catalog_and_legacy_bibliography_preserved():
    catalog = Corpus().catalog
    records = cited_records({"sources": [{"id": "W-IDPS", "url": "https://untrusted.invalid"},
                                         {"id": "invented", "url": "https://untrusted.invalid"}]}, catalog)
    assert list(records) == ["W-IDPS"] and records["W-IDPS"]["url"] == catalog["W-IDPS"]["url"]
    html = answer_html("Findings\n- <script>text</script> [W-IDPS]\n\nSources\n- An older citation", records)
    assert "[W-IDPS]" in html and "&lt;script&gt;" in html and "An older citation" in html


@pytest.mark.parametrize(("error", "summary"), [
    ("Groq rate limit reached.", "rate limit"), ("Groq timed out.", "timed out"),
    ("documents failed (OSError).", "retrieval tool"), ("Synthesis failed validation.", "could not be accepted"),
])
def test_recoverable_error_copy(error, summary):
    assert summary in recovery(error)
