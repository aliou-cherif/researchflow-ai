"""Wire schemas and application-side bounds for untrusted provider output."""
import re
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict

from .state import ToolName

MAX_OBJECTIVES = 8
MAX_TOOL_CALLS = 12
MAX_ROUNDS = 3
MAX_PROVIDER_CALLS = 5  # plan + one assessment per research round + synthesis
MAX_PASSAGES = 12
MAX_QUERY = 160
MAX_HISTORY_MESSAGES = 4
MAX_HISTORY_CHARS = 600


class ProviderIssue(Exception):
    """Only application-authored diagnostics may enter checkpoints."""


class StrictObject(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class ResearchGoal(StrictObject):
    subject: str
    objective: str
    intent: Literal["explain", "compare", "recommend"]
    tool: ToolName
    query: str


class Plan(StrictObject):
    resolved_question: str
    context: Literal["standalone", "follow_up"]
    constraints: list[str]
    exclusions: list[str]
    objectives: list[ResearchGoal]


class Judgment(StrictObject):
    objective: str
    status: Literal["supported", "partial", "missing"]
    evidence: list[str]


class Assessment(StrictObject):
    judgments: list[Judgment]

    @staticmethod
    def wire_schema(objectives: dict) -> dict:
        properties = {}
        for key, goal in objectives.items():
            if goal["candidates"]:
                properties[key] = {
                    "type": "object", "additionalProperties": False, "required": ["status", "evidence"],
                    "properties": {
                        "status": {"type": "string", "enum": ["supported", "partial", "missing"]},
                        "evidence": {"type": "array", "items": {"type": "string", "enum": goal["candidates"]}},
                    },
                }
        return {"type": "object", "additionalProperties": False,
                "properties": properties, "required": list(properties)}

    @classmethod
    def from_wire(cls, content: str, objectives: dict):
        result = json.loads(content)
        expected = {k for k, goal in objectives.items() if goal["candidates"]}
        if not isinstance(result, dict) or set(result) != expected:
            raise ProviderIssue("Assessment omitted or invented an objective.")
        rows = []
        for key in objectives:
            fields = result.get(key, {"status": "missing", "evidence": []})
            if not isinstance(fields, dict) or set(fields) != {"status", "evidence"}:
                raise ProviderIssue("Assessment returned invalid judgment fields.")
            rows.append(Judgment(objective=key, **fields))
        return cls(judgments=rows)


class Statement(StrictObject):
    kind: Literal["finding", "interpretation", "recommendation"]
    text: str
    support: list[str]


class Synthesis(StrictObject):
    statements: list[Statement]


SECRET = re.compile(r"\b(?:gsk_|sk-)[A-Za-z0-9_-]{16,}", re.I)
LINK = re.compile(r"(?:[a-z][a-z0-9+.-]*://|www\.|mailto:|\b[\w-]+\.(?:[a-z]{2,24})\b)", re.I)


def plain(value: str, limit: int) -> str:
    value = value.strip()
    if not 1 <= len(value) <= limit or any(ord(c) < 32 for c in value):
        raise ProviderIssue("Provider returned an empty, multiline or oversized field.")
    if SECRET.search(value) or LINK.search(value) or any(c in value for c in "[]<>"):
        raise ProviderIssue("Provider text contained a prohibited link, identifier or markup.")
    return value
