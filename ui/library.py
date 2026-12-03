"""Conversation names live alongside checkpoints. Checkpoint IDs determine recency."""
import re
import sqlite3
import textwrap
from collections.abc import Callable
from contextlib import closing
from pathlib import Path

from agent.contracts import SECRET
from agent.state import ResearchState
from ui.presentation import message_parts

THREAD = re.compile(r"[A-Za-z0-9_.-]{1,80}")
NEW_TITLE = "New research"
TITLE_LIMIT = 80
RECENT_LIMIT = 6
SCHEMA = """CREATE TABLE IF NOT EXISTS rf_conversation_names (
    thread_id TEXT PRIMARY KEY, first_title TEXT, custom_title TEXT
)"""


def first_title(state: ResearchState) -> str:
    for message in state.get("messages", []):
        role, question = message_parts(message)
        if role == "user" and question.strip():
            break
    else:
        return ""
    text = " ".join(SECRET.sub("[redacted]", question).split()).strip(" .?!")
    subject = re.sub(r"^(?:(?:please|briefly)\s+)*(?:what (?:is|are)|explain|describe|outline|"
                     r"give me an overview of)\s+(?:(?:a|an|the)\s+)?", "", text, flags=re.I) or text
    if subject.lower().startswith("compare "):
        pair = re.split(r"[,;]|\s+and (?:explain|recommend|describe)\b", subject[8:], maxsplit=1, flags=re.I)[0]
        subject = re.sub(r"\s+(?:and|with|versus)\s+", " vs ", pair, count=1, flags=re.I)
    subject = subject.strip() or text
    if not subject:
        return "Research question"
    if len(subject) > 62:
        shortened = textwrap.shorten(subject, width=62, placeholder="…")
        subject = shortened if shortened != "…" else subject[:61] + "…"
    return subject[:1].upper() + subject[1:]


def rename(database: Path, thread: str, value: str) -> None:
    name = " ".join(value.split())
    if not 1 <= len(name) <= TITLE_LIMIT or SECRET.search(name):
        raise ValueError("Use a title of 1–80 characters without credentials.")
    with closing(sqlite3.connect(database, timeout=2)) as db, db:
        db.execute(SCHEMA)
        db.execute("""INSERT INTO rf_conversation_names(thread_id, custom_title) VALUES (?, ?)
                      ON CONFLICT(thread_id) DO UPDATE SET custom_title=excluded.custom_title""",
                   (thread, name))


def navigation(database: Path, thread: str, state: ResearchState,
               snapshot: Callable[[str], ResearchState]) -> tuple[str, dict[str, str]]:
    """Discover legacy/CLI threads by checkpoint key. Read messages only for uncached names."""
    with closing(sqlite3.connect(database, timeout=2)) as db, db:
        db.execute(SCHEMA)
        saved = db.execute("SELECT first_title, custom_title FROM rf_conversation_names WHERE thread_id=?",
                           (thread,)).fetchone()
        initial, custom = saved or (None, None)
        current = initial or first_title(state)
        discovered = {thread: current} if current and not initial else {}
        recent = {}
        # The pinned SqliteSaver stores time-ordered checkpoint IDs. All payloads are decoded
        # through Session.snapshot; this query reads only public thread and checkpoint keys.
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='checkpoints'").fetchone():
            rows = db.execute("""
                SELECT c.thread_id, n.first_title, n.custom_title FROM checkpoints c
                LEFT JOIN rf_conversation_names n ON n.thread_id = c.thread_id
                WHERE c.checkpoint_ns = '' GROUP BY c.thread_id
                ORDER BY MAX(c.checkpoint_id) DESC LIMIT ?
            """, (RECENT_LIMIT + 6,)).fetchall()
            for candidate, original, manual in rows:
                if not THREAD.fullmatch(candidate) or SECRET.search(candidate):
                    continue
                if not original:
                    original = current if candidate == thread else first_title(snapshot(candidate))
                    if not original:  # An interrupted first run has no saved exchange.
                        continue
                    discovered[candidate] = original
                recent[candidate] = manual or original
                if len(recent) == RECENT_LIMIT:
                    break
        db.executemany("""INSERT INTO rf_conversation_names(thread_id, first_title) VALUES (?, ?)
                          ON CONFLICT(thread_id) DO UPDATE SET first_title=excluded.first_title
                          WHERE rf_conversation_names.first_title IS NULL""", discovered.items())
    return custom or current or NEW_TITLE, recent
