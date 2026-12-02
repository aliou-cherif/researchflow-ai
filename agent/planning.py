"""Map supported subjects and requested aspects into independently checkable objectives."""
import re

from .state import Call, Objective, Passage, ToolName
from .tools import tokens
from .contracts import MAX_QUERY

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
    "budget": r"budget|costs?|prices?|afford(?:able)?|low[- ]cost|licen[cs](?:e|ing)|cheap(?:er)?",
    "disadvantages": r"disadvantages?|drawbacks?|limitations?|downsides?",
}
HINTS = {
    "overview": "definition role comparison", "advantages": "benefits strengths tradeoffs",
    "deployment": "placement testing implementation", "budget": "resources staffing licensing",
}
FILLER = set(tokens("explain describe tell me please give provide discuss summarize list also "
                    "about between each both company has have limited enterprise approach system systems "
                    "if then why under constraints using use work works could more detail again "
                    "would you your their main key us go into elaborate on those previously discussed mentioned earlier were"))

# Recognize explicit exclusion clauses separately, before matching positive aspects.
NEGATIVE = re.compile(r"\b(?:but\s+)?(?:(?:do not|don't|without)\s+"
                      r"(?:discuss(?:ing)?|cover(?:ing)?|mention(?:ing)?|includ(?:e|ing))|"
                      r"exclude|excluding|omit|omitting|skip|avoid)\s+([^,.;?!]+)", re.I)


def exclusions(question: str) -> list[str]:
    return [m.group(1).strip()[:100] for m in NEGATIVE.finditer(question)]


def positive_scope(text: str) -> str:
    return NEGATIVE.sub("", text).strip(" ,.;")


def excluded(text: str, terms: list[str]) -> bool:
    for term in terms:
        if _matches(re.escape(term), text):
            return True
        if _matches(r"deploy\w*|rollout", term) and _matches(r"deploy\w*|rollout|pilot|placement", text):
            return True
    return False


def _matches(pattern: str, text: str) -> bool:
    return bool(re.search(r"\b(?:" + pattern + r")\b", text, re.I))


def aspects_of(text: str) -> list[str]:
    return [facet for facet, pattern in ASPECTS.items() if _matches(pattern, text)]


def subjects(text: str, patterns=None) -> list[str]:
    found = [topic for topic, pattern in (patterns or SUBJECTS).items() if _matches(pattern, text)]
    if "AI risk management" in found:
        found.remove("artificial intelligence")
    return found


def plan_turn(question: str, previous: str, prior_topics: list[str],
              corpus_topics=()) -> tuple[str, list[str], list[Objective]]:
    positive = NEGATIVE.sub("", question)
    # Keep the curated aliases first so existing common-topic plans remain stable.
    patterns = {**SUBJECTS, **{t: re.escape(t) for t in corpus_topics if t not in SUBJECTS}}
    topics = subjects(positive, patterns)
    followup = bool(previous and _matches(
        r"what if|what about|how about|they|them|their|it|that|those|the company|"
        r"limited budget|elaborate|tell me more|previously|earlier", positive))
    contextual = followup and not (set(topics) - {"small business"})
    if contextual:
        topics = list(dict.fromkeys([*prior_topics, *topics]))
    resolved = f"{previous[-1000:]} / Follow-up: {question}" if contextual else question
    # Split at a new action, preserving lists such as "IDS, IPS and firewalls".
    clauses = re.split(r"(?:,\s*(?:and\s+)?|\s+and\s+|;\s*)(?=explain\b|recommend\b|"
                       r"compare\b|define\b|describe\b|what\b|how\b|deploy\b)", positive, flags=re.I)
    active = prior_topics if contextual else []
    objectives: list[tuple[str, str, str]] = []
    for clause in clauses:
        named = subjects(clause, patterns)
        if set(named) - {"small business"}:
            active = named
        else:
            active = list(dict.fromkeys([*active, *named]))
        facets = aspects_of(clause)
        for topic in active:
            for facet in facets or ["overview"]:
                if topic != "small business" or len(active) == 1 or facet in {"budget", "deployment"}:
                    objectives.append((topic, facet, ""))
        residue = clause
        for pattern in [*patterns.values(), *ASPECTS.values()]:
            residue = re.sub(r"\b(?:" + pattern + r")\b", " ", residue, flags=re.I)
        specifics = list(dict.fromkeys(t for t in tokens(residue) if t not in FILLER))
        if specifics or not active:
            objectives.append((next(iter(active), ""), "specific", " ".join(specifics) or clause))
    return resolved, topics, [
        Objective(id=f"O{i}", topic=t, facet=f, detail=d)
        for i, (t, f, d) in enumerate(dict.fromkeys(objectives), 1)
    ]


def query_for(obj: Objective) -> str:
    return obj.get("query") or " ".join(filter(None, [obj["topic"], obj["detail"] or obj["facet"]]))[:MAX_QUERY]


def first_call(obj: Objective) -> Call:
    tool: ToolName = "documents" if obj["facet"] == "deployment" or obj["topic"] == "small business" else "simulated_web"
    return Call(tool=obj.get("tool", tool), query=query_for(obj))


def initial_calls(objectives: list[Objective]) -> list[Call]:
    # One broad search per selected index first. Narrow the next search only if
    # its top passages leave a specific objective uncovered.
    terms_by_tool: dict[ToolName, list[str]] = {}
    for objective in objectives:
        call = first_call(objective)
        terms_by_tool.setdefault(call["tool"], []).extend(call["query"].split())
    return [Call(tool=tool, query=" ".join(dict.fromkeys(terms))[:MAX_QUERY])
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
        if "query" in obj:
            choices.append(Call(tool=alternate, query=obj["topic"][:MAX_QUERY]))
        if obj["facet"] in HINTS:
            choices.append(Call(tool="documents", query=f"{base} {HINTS[obj['facet']]}"[:MAX_QUERY]))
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
