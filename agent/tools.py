"""Search a weighted web catalog or rank the text of local notes with BM25."""
import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Callable

from .state import Hit, Passage, ToolName

DATA = Path(__file__).resolve().parents[1] / "data"
STOP = set("a an and are as at be by can do does for from how i in into is it its of on or "
           "our should that the their them these they this to us we what which with would".split())


def tokens(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP]


def _hits(rows: list[tuple[float, Passage]], tool: ToolName, query: str) -> list[Hit]:
    rows.sort(key=lambda pair: (-pair[0], pair[1]["id"]))
    return [Hit(**row, score=round(score, 4), tool=tool, query=query)
            for score, row in rows[:3] if score > 0]


class Corpus:
    def __init__(self, root: Path = DATA):
        self.web: list[Passage] = json.loads((root / "web_index.json").read_text("utf-8"))
        self.notes: list[Passage] = []
        for path in sorted((root / "documents").glob("*.json")):
            document = json.loads(path.read_text("utf-8"))
            passages = document.pop("passages")
            self.notes.extend({**document, **p} for p in passages)
        all_rows = self.web + self.notes
        self.catalog = {p["id"]: p for p in all_rows}
        if len(self.catalog) != len(all_rows):
            raise ValueError("Evidence identifiers must be unique across both collections.")
        self.frequencies = [Counter(tokens(" ".join(
            [p["text"], *p["topics"], *p["facets"]]
        ))) for p in self.notes]
        self.df = Counter(t for counts in self.frequencies for t in counts)
        self.mean_length = sum(c.total() for c in self.frequencies) / max(1, len(self.notes))
        self.dispatch: dict[ToolName, Callable[[str], list[Hit]]] = {
            "simulated_web": self.simulated_web, "documents": self.documents,
        }

    def simulated_web(self, query: str) -> list[Hit]:
        terms = set(tokens(query))
        rows = []
        for p in self.web:
            fields = [(3, p["keywords"]), (2, p["title"]), (1, p["text"])]
            score = sum(weight * len(terms.intersection(tokens(value))) for weight, value in fields)
            rows.append((score, p))
        return _hits(rows, "simulated_web", query)

    def documents(self, query: str) -> list[Hit]:
        # Use document frequency across passages, so rare terms distinguish nearby notes.
        terms = set(tokens(query))
        rows = []
        for p, counts in zip(self.notes, self.frequencies):
            norm = 1.2 * (0.25 + 0.75 * counts.total() / self.mean_length)
            score = 0.0
            for term in terms.intersection(counts):
                idf = math.log1p((len(self.notes) - self.df[term] + 0.5) / (self.df[term] + 0.5))
                score += idf * counts[term] * 2.2 / (counts[term] + norm)
            rows.append((score, p))
        return _hits(rows, "documents", query)
