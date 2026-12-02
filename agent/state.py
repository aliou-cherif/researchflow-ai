"""Only messages use a reducer. Every other channel has one writer per step."""
from typing import Annotated, Literal, NotRequired, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph import add_messages

ToolName = Literal["simulated_web", "documents"]


class Passage(TypedDict):
    id: str
    source_id: str
    title: str
    publisher: str
    url: str
    locator: str
    topics: list[str]
    facets: list[str]
    overview_topics: NotRequired[list[str]]
    text: str
    application: NotRequired[str]
    keywords: NotRequired[str]


class Hit(Passage):
    score: float
    tool: ToolName
    query: str


class Objective(TypedDict):
    id: str
    topic: str
    facet: str
    detail: str


class Call(TypedDict):
    tool: ToolName
    query: str


class Event(TypedDict):
    node: str
    kind: str
    details: dict


class ResearchState(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]
    question: str
    resolved: str
    context: str
    topics: list[str]
    objectives: list[Objective]
    turn_topics: list[str]
    selected_tools: list[ToolName]
    pending: list[Call]
    attempted: list[Call]
    evidence: dict[str, Hit]
    coverage: dict[str, list[str]]
    gaps: list[str]
    rounds: int
    route: Literal["researcher", "responder"]
    reason: str
    events: list[Event]
    errors: list[str]
    mode: str
    answer: str
