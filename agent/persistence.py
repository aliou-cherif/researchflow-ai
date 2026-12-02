import re
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver
from langsmith import tracing_context

from .graph import build_graph
from .contracts import SECRET
from .llm import GroqProvider, ProviderIssue
from .state import ResearchState
from .tools import Corpus


class Session:
    def __init__(self, graph, database: Path):
        self.graph = graph
        self.lock_path = database.with_name(database.name + ".turns.db")

    @staticmethod
    def _config(thread_id: str) -> dict:
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", thread_id):
            raise ValueError("Use 1–80 letters, digits, dots, underscores or hyphens for the thread ID.")
        return {"configurable": {"thread_id": thread_id}}

    def snapshot(self, thread_id: str) -> ResearchState:
        """Read the latest thread state, including messages. An unknown thread returns an empty dict."""
        return self.graph.get_state(self._config(thread_id)).values

    def ask(self, question: str, thread_id: str) -> ResearchState:
        question = question.strip()
        if not question or len(question) > 2000:
            raise ValueError("Enter a research question between 1 and 2,000 characters.")
        config = self._config(thread_id)
        if SECRET.search(question):
            raise ValueError("Remove credentials from the research question.")
        # Checkpoint writes are atomic per step. Serialize whole turns across CLI processes
        # as well, otherwise concurrent invocations can fork the same checkpoint history.
        with closing(sqlite3.connect(self.lock_path, timeout=2)) as guard:
            guard.execute("BEGIN IMMEDIATE")
            with tracing_context(enabled=False):
                return self.graph.invoke({"question": question}, config)


@contextmanager
def open_session(database: Path, *, groq: bool = False, corpus: Corpus | None = None,
                 provider: GroqProvider | None = None):
    database = Path(database).resolve()
    database.parent.mkdir(parents=True, exist_ok=True)
    setup_issue = ""
    owned = None
    if groq and provider is None:
        try:
            owned = provider = GroqProvider.from_environment()
        except ProviderIssue as exc:
            setup_issue = str(exc)
    try:
        with SqliteSaver.from_conn_string(str(database)) as saver:
            yield Session(build_graph(saver, corpus or Corpus(), provider, setup_issue), database)
    finally:
        if owned:
            owned.client.close()
