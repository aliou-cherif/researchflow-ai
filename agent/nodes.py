from langchain_core.messages import AIMessage, HumanMessage

from .contracts import (
    MAX_HISTORY_CHARS, MAX_HISTORY_MESSAGES, MAX_OBJECTIVES, MAX_PROVIDER_CALLS,
    MAX_ROUNDS, MAX_TOOL_CALLS, SECRET, ProviderIssue,
)
from .evaluation import assessment_packet, candidates, offline_coverage, validate_assessment
from .llm import GroqProvider
from .planning import excluded, exclusions, initial_calls, plan_turn, positive_scope, retries, subjects, unique_calls
from .response import render, render_generated, synthesis_packet
from .state import Call, Event, Objective, ResearchState
from .tools import Corpus


def event(node: str, kind: str, **details) -> Event:
    return Event(node=node, kind=kind, details=details)


def history_for_plan(state):
    history = []
    for msg in state.get("messages", [])[-MAX_HISTORY_MESSAGES:]:
        content = str(msg.content).split("\n\nSources\n", 1)[0][:MAX_HISTORY_CHARS]
        if not SECRET.search(content):
            history.append({"role": "user" if msg.type == "human" else "assistant", "text": content})
    return history


def offline_plan(state, corpus):
    prior = [t for topic in state.get("topics", []) for t in (subjects(topic) or [topic])]
    known = sorted({t for passage in corpus.catalog.values() for t in passage["topics"]})
    resolved, topics, goals = plan_turn(state["question"], state.get("context", ""), prior, known)
    notes = []
    if len(goals) > MAX_OBJECTIVES:
        goals = goals[:MAX_OBJECTIVES]
        notes.append(f"Only the first {MAX_OBJECTIVES} research objectives were investigated.")
    return dict(resolved=resolved, turn_topics=topics, objectives=goals, constraints=[],
                exclusions=exclusions(state["question"]), pending=initial_calls(goals), budget_notes=notes)


class Nodes:
    def __init__(self, corpus: Corpus, provider: GroqProvider | None, setup_issue: str):
        self.corpus = corpus
        self.provider = provider
        self.setup_issue = setup_issue

    def planner(self, state: ResearchState) -> dict:
        events = [event("planner", "node_started")]
        errors = []
        provider_calls = 0
        mode = "offline"
        if self.provider:
            history = history_for_plan(state)
            provider_calls = 1
            events.append(event("planner", "provider_call", stage="plan", model=self.provider.model))
            try:
                plan = self.provider.plan(state["question"], history)
                avoid = list(dict.fromkeys(exclusions(state["question"]) + plan.exclusions))
                goals, calls = [], []
                for goal in plan.objectives:
                    need, query = goal.objective.strip(), goal.query.strip()
                    if avoid:
                        need, query = positive_scope(need), positive_scope(query)
                    if not need or not query or excluded(need + " " + query, avoid):
                        continue
                    goals.append(Objective(id=f"O{len(goals) + 1}", topic=goal.subject, facet=goal.intent,
                                           detail=need, query=query, tool=goal.tool))
                    calls.append(Call(tool=goal.tool, query=query))
                if not goals:
                    raise ProviderIssue("Groq produced no in-scope research objectives.")
                if len(goals) != len(plan.objectives):
                    events.append(event("planner", "excluded_work_removed", count=len(plan.objectives) - len(goals)))
                decision = dict(resolved=plan.resolved_question, turn_topics=list(dict.fromkeys(
                    o["topic"] for o in goals)), objectives=goals, constraints=plan.constraints,
                    exclusions=avoid, pending=unique_calls(calls), budget_notes=[])
                mode = "groq"
                events.append(event("planner", "provider_plan", model=self.provider.model,
                                    context=plan.context, history_messages=len(history)))
            except ProviderIssue as exc:
                errors.append(str(exc))
        elif self.setup_issue:
            errors.append(self.setup_issue)
        if mode == "offline":
            decision = offline_plan(state, self.corpus)
        if errors:
            mode = "degraded-offline"
            events.append(event("planner", "recoverable_error", message=errors[-1], fallback="offline_plan"))
        events.append(event("planner", "objectives", resolved=decision["resolved"],
                            objectives=decision["objectives"], constraints=decision["constraints"],
                            exclusions=decision["exclusions"]))
        return dict(**decision, mode=mode, provider_calls=provider_calls, generation="", sources=[],
                    support_quotes={}, assessed={}, selected_tools=list(dict.fromkeys(
                        c["tool"] for c in decision["pending"])), attempted=[], evidence={}, coverage={},
                    gaps=[], rounds=0, reason="", answer="", route="researcher", events=events, errors=errors)

    def researcher(self, state: ResearchState) -> dict:
        number = state["rounds"] + 1
        events = [*state["events"], event("researcher", "node_started", round=number)]
        evidence, errors = state["evidence"].copy(), state["errors"].copy()
        remaining = MAX_TOOL_CALLS - len(state["attempted"])
        calls = state["pending"][:remaining]
        for call in calls:
            tool, query = call["tool"], call["query"]
            events.append(event("researcher", "tool_invoked", round=number, **call))
            try:
                hits = self.corpus.dispatch[tool](query)
            except Exception as exc:
                message = f"{tool} failed ({type(exc).__name__})."
                errors.append(message)
                events.append(event("researcher", "recoverable_error", round=number, **call, message=message))
                continue
            for hit in hits:
                p = self.corpus.catalog.get(hit["id"])
                if p and hit["score"] > 0:
                    evidence.setdefault(p["id"], dict(**p, score=hit["score"], tool=tool, query=query))
            events.append(event("researcher", "tool_result", round=number, **call,
                                count=len(hits), ids=[h["id"] for h in hits]))
        attempted = [*state["attempted"], *calls]
        return dict(rounds=number, evidence=evidence, attempted=attempted, pending=[], events=events,
                    selected_tools=list(dict.fromkeys(c["tool"] for c in attempted)), errors=errors)

    def evaluator(self, state: ResearchState) -> dict:
        events = [*state["events"], event("evaluator", "node_started", round=state["rounds"])]
        calls, mode = state["provider_calls"], state["mode"]
        update = {}
        eligible, quotes = {}, {}
        if mode == "groq":
            eligible = candidates(state, self.corpus)
            quotes = state["support_quotes"]
            gaps = state["gaps"]
            if not any(eligible.values()):
                quotes = {k: {} for k in eligible}
                gaps = list(eligible)
            elif eligible != state["assessed"]:
                try:
                    if calls >= MAX_PROVIDER_CALLS - 1:
                        raise ProviderIssue("Assessment budget exhausted.")
                    calls += 1
                    events.append(event("evaluator", "provider_call", stage="assess", model=self.provider.model))
                    packet = assessment_packet(state, eligible, self.corpus)
                    quotes, gaps = validate_assessment(self.provider.assess(packet), packet)
                    events.append(event("evaluator", "provider_assessment", eligible=eligible))
                except ProviderIssue as exc:
                    # A failed semantic review cannot promote lexical candidates into evidence.
                    # Re-evaluate the actual retrieved hits with the offline planner and its support rules.
                    mode = "degraded-offline"
                    update = offline_plan(state, self.corpus)
                    update.pop("pending")
                    update["errors"] = [*state["errors"], str(exc)]
                    events.append(event("evaluator", "recoverable_error", message=str(exc), fallback="offline_evaluation"))
                    events.append(event("evaluator", "replanned", objectives=update["objectives"]))
            coverage = {k: list(v) for k, v in quotes.items()}
        if mode != "groq":
            coverage = offline_coverage({**state, **update}, self.corpus)
            gaps = [k for k, values in coverage.items() if not values]
            quotes = {}
        objectives = update.get("objectives", state["objectives"])
        missing = [o for o in objectives if o["id"] in gaps]
        remaining = MAX_TOOL_CALLS - len(state["attempted"])
        pending = []
        if not missing:
            reason = "covered"
        elif not remaining:
            reason = "tool_limit"
        elif state["rounds"] >= MAX_ROUNDS:
            reason = "round_limit"
        elif mode == "groq" and calls >= MAX_PROVIDER_CALLS - 1:
            reason = "provider_limit"
        else:
            pending = retries(missing, state["attempted"])[:remaining]
            reason = "untried_search" if pending else "searches_exhausted"
        route = "researcher" if pending else "responder"
        events.extend([event("evaluator", "coverage", candidates=coverage, gaps=gaps),
                       event("evaluator", "routing", target=route, reason=reason, next_calls=pending)])
        return dict(**update, coverage=coverage, support_quotes=quotes, assessed=eligible, gaps=gaps,
                    reason=reason, route=route, events=events, pending=pending, mode=mode, provider_calls=calls)

    def responder(self, state: ResearchState) -> dict:
        choices = {k: ids[0] for k, ids in state["coverage"].items() if ids}
        events = [*state["events"], event("responder", "node_started")]
        mode, errors = state["mode"], state["errors"].copy()
        calls = state["provider_calls"]
        generation = "deterministic" if choices else "insufficient-evidence"
        ids = list(dict.fromkeys(choices.values()))
        if mode == "groq" and choices:
            try:
                if calls >= MAX_PROVIDER_CALLS:
                    raise ProviderIssue("Synthesis budget exhausted.")
                calls += 1
                events.append(event("responder", "provider_call", stage="synthesize", model=self.provider.model))
                output = self.provider.synthesize(synthesis_packet(state))
                answer, ids = render_generated(output, state, self.corpus.catalog)
                generation = "groq"
                events.append(event("responder", "provider_synthesis", statements=len(output.statements)))
            except ProviderIssue as exc:
                mode = "degraded-offline"
                errors.append(str(exc))
                events.append(event("responder", "recoverable_error", message=str(exc), fallback="grounded_renderer"))
        elif mode == "groq":
            mode = "groq-planned"
        if generation != "groq":
            answer, ids = render(state, choices, self.corpus.catalog)
        events.append(event("responder", "completed", citations=ids, mode=mode, generation=generation))
        return dict(answer=answer, context=state["resolved"], topics=state["turn_topics"],
                    messages=[HumanMessage(content=state["question"]), AIMessage(content=answer)],
                    errors=errors, mode=mode, events=events, generation=generation, provider_calls=calls,
                    sources=[self.corpus.catalog[i] for i in ids])
