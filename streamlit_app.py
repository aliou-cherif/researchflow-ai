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
from ui import library
from ui.presentation import is_latest, message_parts, render_message, safe

ROOT = Path(__file__).resolve().parent
DATABASE = Path(os.getenv("RESEARCHFLOW_UI_DATABASE") or ROOT / ".runtime" / "research.sqlite")
EXAMPLES = (
    ("Network security", "Compare IDS and IPS for a small enterprise."),
    ("Network fundamentals", "What are the trade-offs of DNS caching?"),
    ("Zero trust", "What is zero trust?"),
    ("AI governance", "What is the AI Risk Management Framework?"),
)


def new_id():
    return "rf-" + uuid4().hex


def select_thread(thread):
    st.session_state.thread = thread
    st.query_params["thread"] = thread
    st.session_state.pop("pending_question", None)


def start_thread():
    select_thread(new_id())


def storage_error(exc):
    if isinstance(exc, sqlite3.OperationalError) and any(
            word in str(exc).lower() for word in ("locked", "busy")):
        return "Another research turn is using local storage. Wait a moment and try again."
    return "Local research storage could not complete this operation. Reopen this conversation and try again."


def restore(thread):
    with persistence.open_session(DATABASE) as session:
        return session.snapshot(thread)


def sidebar(corpus, thread, title, recent):
    with st.sidebar:
        st.html('<div class="rf-brand"><span class="rf-mark" aria-hidden="true"><i></i><i></i><i></i>'
                '</span><span>ResearchFlow <small>AI</small></span></div>')
        st.button("＋  New research", key="new", width="stretch", type="primary",
                  on_click=start_thread)
        with st.container(key="library_nav", gap="xxsmall"):
            label = "Recent research" if recent else "Conversation"
            st.html(f'<div class="rf-byline">{label}</div>')
            titles = recent if thread in recent else {thread: title, **recent}
            for item, name in titles.items():
                if item == thread:
                    st.html(f'<div class="rf-active" aria-current="page"><span>Current</span>'
                            f'<strong>{safe(name)}</strong></div>')
                else:
                    # Button labels accept Markdown. Escape punctuation so saved names stay plain text.
                    label = re.sub(r"([^\w\s])", r"\\\1", name)
                    st.button(label, key="open_" + item, width="stretch", type="tertiary",
                              on_click=select_thread, args=(item,))
        with st.expander("Conversation details"):
            with st.form("rename_" + thread, border=False):
                name = st.text_input("Conversation title", value=title, key=f"name_{thread}_{title}")
                if st.form_submit_button("Save title"):
                    try:
                        library.rename(DATABASE, thread, name)
                    except ValueError:
                        st.warning("Use a title of 1–80 characters without credentials.")
                    except (sqlite3.Error, OSError) as exc:
                        st.error(storage_error(exc))
                    else:
                        st.rerun()
            st.caption("Bookmark this page or keep the conversation ID to reopen it.")
            st.code(thread, language=None)
            with st.form("resume_form", border=False):
                thread_id = st.text_input("Saved conversation ID", key="resume_id").strip()
                if st.form_submit_button("Resume"):
                    if not library.THREAD.fullmatch(thread_id) or SECRET.search(thread_id):
                        st.warning("Use a valid conversation ID of up to 80 letters, digits, dots, underscores or hyphens.")
                    else:
                        try:
                            saved = restore(thread_id)
                        except (sqlite3.Error, OSError, RuntimeError) as exc:
                            st.error(storage_error(exc))
                        else:
                            if saved.get("messages"):
                                select_thread(thread_id)
                                st.rerun()
                            else:
                                st.warning("No saved conversation has this ID.")
        with st.container(key="mode_settings", gap="xxsmall"):
            mode = st.radio("Mode for the next question", ["Offline", "Groq"], horizontal=True, key="requested")
            configured = bool((os.getenv("GROQ_API_KEY") or
                               dotenv_values(ROOT / ".env", interpolate=False).get("GROQ_API_KEY") or "").strip())
            st.caption("Groq credential configured locally" if configured else "Groq credential missing · offline available")
            if mode == "Groq":
                st.caption("Groq receives your question and bounded context." if configured
                           else "With no credential, the next answer uses offline fallback.")
        with st.expander("Corpus & privacy"):
            st.write(f"Search covers {len(corpus.web)} bundled web records and {len(corpus.notes)} local document "
                     "passages. The web index simulates search. Conversations are stored locally in SQLite.")
            st.write("Use public questions. Groq receives your question, bounded history and selected public "
                     "evidence. Offline questions stay on this computer.")
    return mode


def queue_example(question):
    st.session_state.pending_question = (st.session_state.thread, question)


def queue_input(key):
    queue_example(st.session_state[key])


def empty_workspace():
    st.html('<section class="rf-hero"><div class="rf-kicker">Research workspace</div>'
            '<h1>What would you like to <em>research?</em></h1>'
            '<p>Explore a technical question through cited evidence from the local collection.</p></section>')
    st.html('<div class="rf-byline">Suggested questions</div>')
    with st.container(key="examples", gap=None):
        for topic, question in EXAMPLES:
            st.button(f"**{topic}**  \n{question}", width="stretch", key=f"ask_{topic}",
                      on_click=queue_example, args=(question,))


def conversation(state, catalog, title):
    messages = [message_parts(m) for m in state.get("messages", [])]
    if not messages:
        empty_workspace()
        return
    turns = sum(role == "assistant" for role, _ in messages)
    st.html(f'<div class="rf-head"><h1>{safe(title)}</h1><span class="rf-byline">'
            f'{turns} completed {"turn" if turns == 1 else "turns"}</span></div>')
    paired = is_latest(state, messages)
    earlier = messages[:-2] if paired else messages
    # Keep the preceding exchange in the reading flow. Older pages retain their saved text.
    archive, previous = earlier[:-2], earlier[-2:]
    if archive:
        with st.expander(f"Earlier messages ({len(archive)})"):
            if len(archive) > 8:
                pages = (len(archive) + 7) // 8
                page = st.number_input(f"History page of {pages} (1 is most recent)",
                                       min_value=1, max_value=pages, key=f"history_{st.session_state.thread}")
                end = len(archive) - (page - 1) * 8
                archive = archive[max(0, end - 8):end]
            for role, content in archive:
                render_message(role, content)
    for role, content in previous:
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
    if url_thread and library.THREAD.fullmatch(url_thread) and not SECRET.search(url_thread):
        st.session_state.thread = url_thread
    elif url_thread or "thread" not in st.session_state:
        select_thread(new_id())
        if url_thread:
            st.warning("The conversation link was invalid. A fresh workspace is open.")
    corpus = Corpus()
    thread = st.session_state.thread
    try:
        with persistence.open_session(DATABASE, corpus=corpus) as session:
            state = session.snapshot(thread)
            try:
                title, recent = library.navigation(DATABASE, thread, state, session.snapshot)
            except (sqlite3.Error, OSError, RuntimeError):
                title, recent = library.first_title(state) or library.NEW_TITLE, {}
                st.warning("Recent research is unavailable. Your conversation is still accessible by bookmark or ID.")
    except (sqlite3.Error, OSError, RuntimeError) as exc:
        st.error(storage_error(exc))
        st.stop()

    mode = sidebar(corpus, thread, title, recent)
    body = st.container()
    # Validate the complete submission below. A widget limit can silently truncate a pasted question.
    key = f"question_{thread}"
    st.chat_input("Ask a question or follow-up…", key=key, on_submit=queue_input, args=(key,))
    pending = st.session_state.pop("pending_question", None)
    if pending and pending[0] == thread:
        question = pending[1]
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
                        session.ask(question, thread)
                except (sqlite3.Error, OSError, RuntimeError, ValueError) as exc:
                    st.error(storage_error(exc))
                except Exception:
                    # Provider and retrieval failures normally arrive as typed, completed state.
                    st.error("The research turn could not finish. Reopen the conversation to check its latest checkpoint.")
                else:
                    # Refresh names and navigation from the committed turn without replaying the submission.
                    st.rerun()
    with body:
        conversation(state, corpus.catalog, title)


if __name__ == "__main__":
    main()
