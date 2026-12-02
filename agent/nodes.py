from langchain_core.messages import AIMessage, HumanMessage

from .llm import GroqProvider, ProviderIssue
from .planning import first_call, initial_calls, plan_turn, retries, supports, unique_calls
from .response import label, render, validate_selection
from .state import Event, ResearchState
from .tools import Corpus

MAX_ROUNDS = 3


def event(node: str, kind: str, **details) -> Event:
    return Event(node=node, kind=kind, details=details)


class Nodes:
    def __init__(self, corpus: Corpus, provider: GroqProvider | None, setup_issue: str):
        self.corpus = corpus
        self.provider = provider
        self.setup_issue = setup_issue

    def planner(self, state: ResearchState) -> dict:
        resolved, topics, goals = plan_turn(state["question"], state.get("context", ""),
                                           state.get("topics", []))
        calls = initial_calls(goals)
        events = [event("planner", "node_started"), event("planner", "objectives",
                  resolved=resolved, objectives=goals)]
        errors = [self.setup_issue] if self.setup_issue else []
        if self.provider:
            try:
                calls = self.provider.plan(resolved, goals)
                events.append(event("planner", "provider_plan", model=self.provider.model))
            except ProviderIssue as exc:
                errors.append(str(exc))
        mode = "groq" if self.provider else "offline"
        if errors:
            mode = "degraded-offline"
            events.append(event("planner", "recoverable_error", message=errors[-1]))
        calls = unique_calls(calls)
        # Reset every turn-local channel. Context and messages commit together in responder.
        return dict(resolved=resolved, turn_topics=topics, objectives=goals, mode=mode,
                    pending=calls, selected_tools=list(dict.fromkeys(c["tool"] for c in calls)),
                    attempted=[], evidence={}, coverage={}, gaps=[], rounds=0, reason="", answer="",
                    route="researcher", events=events, errors=errors)

    def researcher(self, state: ResearchState) -> dict:
        number = state["rounds"] + 1
        events = [*state["events"], event("researcher", "node_started", round=number)]
        evidence, errors = state["evidence"].copy(), state["errors"].copy()
        for call in state["pending"]:
            tool, query = call["tool"], call["query"]
            events.append(event("researcher", "tool_invoked", round=number, **call))
            try:
                hits = self.corpus.dispatch[tool](query)
            except Exception as exc:
                # A failing tool may carry sensitive data in its message. Record the type only.
                message = f"{tool} failed ({type(exc).__name__})."
                errors.append(message)
                events.append(event("researcher", "recoverable_error", round=number, **call, message=message))
                continue
            for hit in hits:
                # First successful retrieval stays attributable to its exact tool and query.
                evidence.setdefault(hit["id"], hit)
            events.append(event("researcher", "tool_result", round=number, **call,
                                count=len(hits), ids=[h["id"] for h in hits]))
        attempted = [*state["attempted"], *state["pending"]]
        return dict(rounds=number, evidence=evidence, attempted=attempted, pending=[], events=events,
                    selected_tools=list(dict.fromkeys(c["tool"] for c in attempted)), errors=errors)

    def evaluator(self, state: ResearchState) -> dict:
        coverage = {}
        for obj in state["objectives"]:
            candidates = [h for h in state["evidence"].values()
                          if h["id"] in self.corpus.catalog and supports(obj, self.corpus.catalog[h["id"]])]
            # Favor focused passages. Scores are comparable only within the same tool.
            candidates.sort(key=lambda h: (h["tool"] != first_call(obj)["tool"],
                            len(h["facets"]), h["tool"], -h["score"], h["id"]))
            coverage[obj["id"]] = [h["id"] for h in candidates]
        missing = [obj for obj in state["objectives"] if not coverage[obj["id"]]]
        pending = []
        if not missing:
            reason = "covered"
        elif state["rounds"] >= MAX_ROUNDS:
            reason = "round_limit"
        else:
            pending = retries(missing, state["attempted"])
            reason = "untried_search" if pending else "searches_exhausted"
        route = "researcher" if pending else "responder"
        gaps = [obj["id"] for obj in missing]
        events = [*state["events"], event("evaluator", "node_started", round=state["rounds"]),
                  event("evaluator", "coverage", candidates=coverage, gaps=gaps),
                  event("evaluator", "routing", target=route, reason=reason, next_calls=pending)]
        return dict(coverage=coverage, gaps=gaps, reason=reason, route=route, events=events, pending=pending)

    def responder(self, state: ResearchState) -> dict:
        choices = {k: ids[0] for k, ids in state["coverage"].items() if ids}
        events = [*state["events"], event("responder", "node_started")]
        mode, errors = state["mode"], state["errors"].copy()
        # A second request is useful only when at least one objective has competing passages.
        if self.provider and mode == "groq" and any(len(v) > 1 for v in state["coverage"].values()):
            candidates = {
                o["id"]: {"objective": label(o), "passages": {
                    i: self.corpus.catalog[i]["text"] for i in state["coverage"][o["id"]]}}
                for o in state["objectives"] if state["coverage"][o["id"]]
            }
            try:
                proposed = self.provider.select(state["resolved"], candidates)
                validate_selection(proposed, state["coverage"])
                choices = proposed
                events.append(event("responder", "provider_selection", model=self.provider.model))
            except ProviderIssue as exc:
                mode = "degraded-offline"
                errors.append(str(exc))
                events.append(event("responder", "recoverable_error", message=str(exc)))
        answer = render(state, choices, self.corpus.catalog)
        events.append(event("responder", "completed", citations=list(dict.fromkeys(choices.values())), mode=mode))
        return dict(answer=answer, context=state["resolved"], topics=state["turn_topics"],
                    messages=[HumanMessage(content=state["question"]), AIMessage(content=answer)],
                    errors=errors, mode=mode, events=events)
