"""Map supported subjects and requested aspects into independently checkable objectives."""
import re

from .state import Call, Objective, Passage, ToolName
from .tools import tokens

SUBJECTS = {
    "IDS": r"ids|idps|intrusion detection(?: systems?)?",
    "IPS": r"ips|idps|intrusion prevention(?: systems?)?",
    "firewalls": r"firewalls?",
    "zero trust": r"zero[- ]trust|zta",
    "incident response": r"incident (?:response|handling)",
    "AI risk management": r"(?:ai|artificial intelligence) (?:risk management|risks?|governance|rmf)",
    "artificial intelligence": r"ai|artificial intelligence",
    "network security": r"network security",
    "Suricata": r"suricata",
    "small business": r"small (?:business(?:es)?|compan(?:y|ies)|enterprise[s]?)|smb[s]?",
}
ASPECTS = {
    "overview": r"compare|comparison|difference[s]?|versus|vs|define|overview|what (?:is|are)",
    "advantages": r"advantages?|benefits?|strengths?|trade[- ]?offs?",
    "deployment": r"deploy(?:ment|ing)?|strategy|rollout|implement(?:ation)?|recommend(?:ation[s]?)?",
    "budget": r"budget|afford(?:able)?|low[- ]cost|licen[cs](?:e|ing)|cheap(?:er)?",
}
HINTS = {
    "overview": "definition role comparison", "advantages": "benefits strengths tradeoffs",
    "deployment": "placement testing implementation", "budget": "resources staffing licensing",
}
FILLER = set(tokens("explain describe tell me please give provide discuss summarize list also "
                    "about between each both company has have limited enterprise approach system systems "
                    "if then why under constraints using use work works could more detail again "
                    "would you your their main key us go into elaborate on those"))


def _matches(pattern: str, text: str) -> bool:
    return bool(re.search(r"\b(?:" + pattern + r")\b", text, re.I))


def subjects(text: str) -> list[str]:
    found = [topic for topic, pattern in SUBJECTS.items() if _matches(pattern, text)]
    if "AI risk management" in found:
        found.remove("artificial intelligence")
    return found


def plan_turn(question: str, previous: str, prior_topics: list[str]) -> tuple[str, list[str], list[Objective]]:
    topics = subjects(question)
    followup = bool(previous and _matches(
        r"what if|what about|how about|they|them|their|it|that|those|the company|"
        r"limited budget|elaborate|tell me more", question))
    contextual = followup and not (set(topics) - {"small business"})
    if contextual:
        topics = list(dict.fromkeys([*prior_topics, *topics]))
    resolved = f"{previous[-1000:]} / Follow-up: {question}" if contextual else question
    # Split at a new action, preserving lists such as "IDS, IPS and firewalls".
    clauses = re.split(r"(?:,\s*(?:and\s+)?|\s+and\s+|;\s*)(?=explain\b|recommend\b|"
                       r"compare\b|define\b|describe\b|what\b|how\b|deploy\b)", question, flags=re.I)
    active = prior_topics if contextual else []
    objectives: list[tuple[str, str, str]] = []
    for clause in clauses:
        named = subjects(clause)
        if set(named) - {"small business"}:
            active = named
        else:
            active = list(dict.fromkeys([*active, *named]))
        facets = [facet for facet, pattern in ASPECTS.items() if _matches(pattern, clause)]
        for topic in active:
            for facet in facets or ["overview"]:
                if topic != "small business" or len(active) == 1 or facet in {"budget", "deployment"}:
                    objectives.append((topic, facet, ""))
        residue = clause
        for pattern in [*SUBJECTS.values(), *ASPECTS.values()]:
            residue = re.sub(r"\b(?:" + pattern + r")\b", " ", residue, flags=re.I)
        specifics = list(dict.fromkeys(t for t in tokens(residue) if t not in FILLER))
        if specifics or not active:
            objectives.append((next(iter(active), ""), "specific", " ".join(specifics) or clause))
    return resolved, topics, [
        Objective(id=f"O{i}", topic=t, facet=f, detail=d)
        for i, (t, f, d) in enumerate(dict.fromkeys(objectives), 1)
    ]


def query_for(obj: Objective) -> str:
    return " ".join(filter(None, [obj["topic"], obj["detail"] or obj["facet"]]))


def first_call(obj: Objective) -> Call:
    tool: ToolName = "documents" if obj["facet"] == "deployment" or obj["topic"] == "small business" else "simulated_web"
    return Call(tool=tool, query=query_for(obj))


def initial_calls(objectives: list[Objective]) -> list[Call]:
    # One broad search per selected index first. Narrow the next search only if
    # its top passages leave a specific objective uncovered.
    terms_by_tool: dict[ToolName, list[str]] = {}
    for objective in objectives:
        call = first_call(objective)
        terms_by_tool.setdefault(call["tool"], []).extend(call["query"].split())
    return [Call(tool=tool, query=" ".join(dict.fromkeys(terms)))
            for tool, terms in terms_by_tool.items()]


def unique_calls(calls: list[Call]) -> list[Call]:
    seen = set()
    result = []
    for call in calls:
        # Both indexes ignore word order, stop words, case and repetition.
        key = (call["tool"], frozenset(tokens(call["query"])))
        if key not in seen:
            seen.add(key)
            result.append(call)
    return result


def retries(missing: list[Objective], attempted: list[Call]) -> list[Call]:
    candidates = []
    for obj in missing:
        base = query_for(obj)
        first = first_call(obj)["tool"]
        alternate: ToolName = "documents" if first == "simulated_web" else "simulated_web"
        choices = [Call(tool=alternate, query=base), Call(tool=first, query=base)]
        if obj["facet"] in HINTS:
            choices.append(Call(tool="documents", query=f"{base} {HINTS[obj['facet']]}"))
        for choice in choices:
            if len(unique_calls([*attempted, choice])) > len(attempted):
                candidates.append(choice)
                break
    return unique_calls(candidates)


def supports(obj: Objective, passage: Passage) -> bool:
    if obj["topic"] and obj["topic"] not in passage["topics"]:
        return False
    if obj["facet"] == "specific":
        required = set(tokens(obj["detail"]))
        return bool(required and required <= set(tokens(passage["text"])))
    if obj["facet"] == "overview" and "overview_topics" in passage:
        return obj["topic"] in passage["overview_topics"]
    return obj["facet"] in passage["facets"]
