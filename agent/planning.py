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
    "AI risk management": r"ai(?: risk management)?|artificial intelligence|ai rmf",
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
    "overview": "definition role comparison", "advantages": "benefits passive inline",
    "deployment": "placement testing implementation", "budget": "resources staffing licensing",
}
FILLER = set(tokens("explain describe tell me please give provide discuss summarize list also "
                    "about between each both company has have limited enterprise approach system systems "
                    "if then why under constraints using use work works could more detail again "
                    "would you your their main key us go into elaborate on those"))


def _matches(pattern: str, text: str) -> bool:
    return bool(re.search(r"\b(?:" + pattern + r")\b", text, re.I))


def plan_turn(question: str, previous: str, prior_topics: list[str]):
    topics = [topic for topic, pattern in SUBJECTS.items() if _matches(pattern, question)]
    followup = bool(previous and _matches(
        r"what if|what about|how about|they|them|their|it|that|those|the company|"
        r"limited budget|elaborate|tell me more", question))
    contextual = followup and not (set(topics) - {"small business"})
    if contextual:
        topics = list(dict.fromkeys([*prior_topics, *topics]))
    resolved = f"{previous[-1000:]} / Follow-up: {question}" if contextual else question
    facets = [facet for facet, pattern in ASPECTS.items() if _matches(pattern, question)]
    residue = question
    for pattern in [*SUBJECTS.values(), *ASPECTS.values()]:
        residue = re.sub(r"\b(?:" + pattern + r")\b", " ", residue, flags=re.I)
    specifics = list(dict.fromkeys(t for t in tokens(residue) if t not in FILLER))

    objectives = []
    for topic in topics:
        for facet in facets or ["overview"]:
            # Enterprise size qualifies the deployment or cost question.
            if topic == "small business" and len(topics) > 1 and facet != "budget":
                continue
            objectives.append((topic, facet, ""))
    if specifics or not objectives:
        # Preserve unfamiliar parts of mixed questions as explicit evidence gaps.
        topic = next(iter(topics), "")
        objectives.append((topic, "specific", " ".join(specifics) or question))
    return resolved, topics, [
        Objective(id=f"O{i}", topic=t, facet=f, detail=d)
        for i, (t, f, d) in enumerate(objectives, 1)
    ]


def query_for(obj: Objective) -> str:
    return " ".join(filter(None, [obj["topic"], obj["detail"] or obj["facet"]]))


def first_call(obj: Objective) -> Call:
    tool: ToolName = "documents" if obj["facet"] == "deployment" or obj["topic"] == "small business" else "simulated_web"
    return Call(tool=tool, query=query_for(obj))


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
    return obj["facet"] in passage["facets"]
