"""Local research workspace. SQLite owns conversation state across browser sessions."""
import os
import re
import sqlite3
from pathlib import Path
from uuid import uuid4

import streamlit as st
from dotenv import dotenv_values

from agent import persistence
from agent.contracts import SECRET
from agent.tools import Corpus
from ui.presentation import is_latest, message_parts, render_message, safe

ROOT = Path(__file__).resolve().parent
DATABASE = Path(os.getenv("RESEARCHFLOW_UI_DATABASE") or ROOT / ".runtime" / "research.sqlite")
THREAD = re.compile(r"[A-Za-z0-9_.-]{1,80}")
EXAMPLES = (
    ("Network security", "Compare IDS and IPS for a small enterprise."),
    ("Network fundamentals", "How does DNS caching affect lookups?"),
    ("Zero trust", "What role does identity play in zero trust?"),
    ("AI governance", "How does the AI RMF organize risk management?"),
)


def new_id():
    return "rf-" + uuid4().hex


def select_thread(thread):
    st.session_state.thread = thread
    st.query_params["thread"] = thread
    st.session_state.pop("example_question", None)


def storage_error(exc):
    if isinstance(exc, sqlite3.OperationalError) and any(
            word in str(exc).lower() for word in ("locked", "busy")):
        return "Another research turn is using local storage. Wait a moment and try again."
    return "Local research storage could not complete this operation. Reopen this conversation and try again."


def restore(thread):
    with persistence.open_session(DATABASE) as session:
        return session.snapshot(thread)


def sidebar(corpus):
    with st.sidebar:
        st.html('<div class="rf-brand"><span class="rf-mark" aria-hidden="true"><i></i><i></i><i></i>'
                '</span><span>ResearchFlow <small>AI</small></span></div>'
                '<p class="rf-description">An evidence-driven research assistant.</p>')
        if st.button("＋  New conversation", key="new", width="stretch", type="primary"):
            select_thread(new_id())
        st.html('<div class="rf-byline">Current conversation</div>'
                f'<div class="rf-thread">{safe(st.session_state.thread)}</div>')
        with st.expander("Resume a conversation"):
            with st.form("resume_form"):
                thread = st.text_input("Saved conversation ID").strip()
                if st.form_submit_button("Resume", width="stretch"):
                    if not THREAD.fullmatch(thread) or SECRET.search(thread):
                        st.warning("Use a valid conversation ID of up to 80 letters, digits, dots, underscores or hyphens.")
                    else:
                        try:
                            saved = restore(thread)
                        except (sqlite3.Error, OSError, RuntimeError) as exc:
                            st.error(storage_error(exc))
                        else:
                            if saved:
                                select_thread(thread)
                                st.rerun()
                            else:
                                st.warning("No saved conversation has this ID.")
        st.divider()
        mode = st.radio("Mode for the next question", ["Offline", "Groq"], horizontal=True, key="requested")
        configured = bool((os.getenv("GROQ_API_KEY") or
                           dotenv_values(ROOT / ".env", interpolate=False).get("GROQ_API_KEY") or "").strip())
        st.caption("Groq credential configured" if configured else "Groq credential missing · offline available")
        if mode == "Groq":
            st.caption("Groq receives your question and bounded context." if configured
                       else "This turn will use the offline fallback until a credential is configured.")
        st.html(f'<div class="rf-library"><strong>Bundled research corpus</strong>'
                f'<div class="rf-note">{len(corpus.web)} simulated web records · {len(corpus.notes)} document passages. '
                'Retrieval searches this local collection.</div></div>')
        with st.expander("Privacy & storage"):
            st.write("Conversations are stored locally in SQLite. Groq receives your question, bounded "
                     "conversation context and selected public evidence. Use public questions only. "
                     "Offline mode runs entirely on this computer.")
    return mode


def queue_example(question):
    st.session_state.example_question = question


def empty_workspace():
    st.html('<section class="rf-hero"><div class="rf-kicker">Research workspace</div>'
            '<h1>What would you like to <em>research?</em></h1>'
            '<p>Ask a technical question, explore the cited passages, and follow the work '
            'from the first search to the final answer.</p></section>')
    st.html('<div class="rf-byline">Start with a question</div>')
    with st.container(key="examples"):
        for offset in (0, 2):
            for col, (topic, question) in zip(st.columns(2), EXAMPLES[offset:offset + 2]):
                col.button(f"**{topic}**  \n{question}", width="stretch", key=f"ask_{topic}",
                           on_click=queue_example, args=(question,))


def conversation(state, catalog):
    messages = [message_parts(m) for m in state.get("messages", [])]
    if not messages:
        empty_workspace()
        return
    turns = sum(role == "assistant" for role, _ in messages)
    st.html(f'<div class="rf-head"><h1>Research conversation</h1><span class="rf-byline">'
            f'{turns} completed {"turn" if turns == 1 else "turns"}</span></div>')
    paired = is_latest(state, messages)
    earlier = messages[:-2] if paired else messages
    if earlier:
        with st.expander(f"Earlier messages ({len(earlier)})", expanded=not paired):
            if len(earlier) > 8:
                pages = (len(earlier) + 7) // 8
                page = st.number_input(f"History page of {pages} (1 is most recent)",
                                       min_value=1, max_value=pages, key=f"history_{st.session_state.thread}")
                end = len(earlier) - (page - 1) * 8
                earlier = earlier[max(0, end - 8):end]
            for role, content in earlier:
                render_message(role, content)
    if paired:
        render_message(*messages[-2])
        render_message(*messages[-1], latest=state, catalog=catalog)
    elif state.get("events") and not state.get("answer"):
        st.info("The latest turn has no completed response. Earlier messages are available above.")


def main():
    st.set_page_config(page_title="ResearchFlow AI", layout="centered",
                       initial_sidebar_state="auto")
    st.html(ROOT / "ui" / "workspace.css")
    url_thread = st.query_params.get("thread")
    if url_thread and THREAD.fullmatch(url_thread) and not SECRET.search(url_thread):
        st.session_state.thread = url_thread
    elif url_thread or "thread" not in st.session_state:
        select_thread(new_id())
        if url_thread:
            st.warning("The conversation link was invalid. A fresh workspace is open.")
    corpus = Corpus()
    mode = sidebar(corpus)
    thread = st.session_state.thread
    try:
        state = restore(thread)
    except (sqlite3.Error, OSError, RuntimeError) as exc:
        st.error(storage_error(exc))
        st.stop()

    body = st.container()
    # Validate the complete submission below. A widget limit can silently truncate a pasted question.
    entry = st.chat_input("Ask a question or follow-up…", key=f"question_{thread}")
    pending = st.session_state.pop("example_question", None)
    question = entry if entry is not None else pending
    if question is not None:
        with body:
            if not question.strip() or len(question.strip()) > 2000:
                st.warning("Enter a research question between 1 and 2,000 characters.")
            elif SECRET.search(question):
                st.warning("Remove credentials before submitting your question.")
            else:
                try:
                    with st.spinner("Researching your question…"), persistence.open_session(
                        DATABASE, groq=mode == "Groq", corpus=corpus
                    ) as session:
                        state = session.ask(question, thread)
                except (sqlite3.Error, OSError, RuntimeError, ValueError) as exc:
                    st.error(storage_error(exc))
                except Exception:
                    # Provider and retrieval failures normally arrive as typed, completed state.
                    st.error("The research turn could not finish. Reopen the conversation to check its latest checkpoint.")
    with body:
        conversation(state, corpus.catalog)


if __name__ == "__main__":
    main()
