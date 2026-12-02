"""Separate lexical candidates from attributable support for a research objective."""
from collections import Counter

from .contracts import Assessment, MAX_PASSAGES, ProviderIssue
from .planning import FILLER, aspects_of, excluded, first_call, subjects, supports
from .state import Objective, Passage, ResearchState
from .tools import Corpus, tokens

GENERIC = FILLER | set("explain role function overview mechanism specific information affect affects "
                        "compares compare process technical topic previously describe determine "
                        "identify people works why happens during discuss using when".split())


def words(text: str) -> set[str]:
    # Normalize common English inflections (monitor/monitors/monitoring, alert/alerting).
    result = set()
    for word in tokens(text):
        if word in GENERIC:
            continue
        if len(word) > 6 and word.endswith("ing"):
            word = word[:-3]
        elif len(word) > 4 and word.endswith("s") and not word.endswith(("ss", "us", "ys")):
            word = word[:-1]
        result.add(word)
    return result


def lexical(obj: Objective, p: Passage) -> tuple[int, int]:
    topic = words(obj["topic"])
    focus = words(obj["detail"] or obj["topic"])
    content = words(" ".join([p["text"], *p["topics"], *p["facets"], p.get("keywords", "")]))
    return len(topic & content), len(focus & content)


def offline_coverage(state: ResearchState, corpus: Corpus) -> dict[str, list[str]]:
    coverage = {}
    for obj in state["objectives"]:
        ranked = []
        for key, hit in state["evidence"].items():
            p = corpus.catalog.get(key)
            if not p or excluded(p["text"], state["exclusions"]):
                continue
            supported = supports(obj, p)
            if not supported and obj["facet"] == "specific":
                # Require distinctive detail in the passage itself, not just shared topic tags.
                required = words(obj["detail"])
                found = required & words(p["text"])
                supported = (len(found) >= 2 and len(found) >= 0.7 * len(required)
                             and (not obj["topic"] or obj["topic"] in p["topics"]))
            if supported:
                ranked.append((hit["tool"] != first_call(obj)["tool"], len(p["facets"]),
                               hit["tool"], -hit["score"], key))
        coverage[obj["id"]] = [row[-1] for row in sorted(ranked)]
    return coverage


def candidates(state: ResearchState, corpus: Corpus) -> dict[str, list[str]]:
    by_goal = {}
    for obj in state["objectives"]:
        scope = set(subjects(obj["topic"] + " " + obj["detail"]))
        aspects = set(aspects_of(obj["detail"])) - {"overview"}
        ranked = []
        for key in state["evidence"]:
            p = corpus.catalog.get(key)
            if not p or excluded(p["text"], state["exclusions"]):
                continue
            # When the catalog explicitly distinguishes an aspect for this subject,
            # a generic definition alone cannot establish a benefit, drawback or deployment practice.
            if scope.intersection(p["topics"]):
                if aspects and not aspects.intersection(p["facets"]):
                    continue
                if not aspects and p.get("overview_topics") and not scope.intersection(p["overview_topics"]):
                    continue
            anchor, overlap = lexical(obj, p)
            if anchor or overlap >= 2:
                ranked.append((-anchor, -overlap, key))
        by_goal[obj["id"]] = [row[-1] for row in sorted(ranked)[:5]]
    # Round-robin allocation prevents an early objective from consuming the full packet.
    admitted = {}
    for rank in range(5):
        for ids in by_goal.values():
            if rank < len(ids) and len(admitted) < MAX_PASSAGES:
                admitted[ids[rank]] = True
    return {k: [i for i in ids if i in admitted] for k, ids in by_goal.items()}


def assessment_packet(state, eligible, corpus):
    return {"question": state["resolved"], "constraints": state["constraints"],
            "exclusions": state["exclusions"], "objectives": {
                o["id"]: {"need": o["detail"], "candidates": eligible[o["id"]]}
                for o in state["objectives"]},
            "passages": {i: corpus.catalog[i]["text"][:480] for ids in eligible.values() for i in ids}}


def validate_assessment(result: Assessment, packet: dict):
    by_goal = packet["objectives"]
    if Counter(j.objective for j in result.judgments) != Counter(by_goal.keys()):
        raise ProviderIssue("Assessment omitted, duplicated or invented an objective.")
    quotes, gaps = {}, []
    for j in result.judgments:
        if (j.status != "missing") != bool(j.evidence) or len(j.evidence) > 3:
            raise ProviderIssue("Assessment status did not match its evidence.")
        support = {}
        for pid in dict.fromkeys(j.evidence):
            if pid not in by_goal[j.objective]["candidates"]:
                raise ProviderIssue("Assessment cited an unavailable excerpt.")
            support[pid] = packet["passages"][pid]
        quotes[j.objective] = support
        if j.status != "supported":
            gaps.append(j.objective)
    return quotes, gaps
