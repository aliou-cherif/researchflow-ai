"""Render deterministic or validated generated statements with application-owned citations."""
import re

from .contracts import ProviderIssue, Synthesis, plain
from .evaluation import words
from .planning import excluded
from .state import Objective, Passage, ResearchState


def label(obj: Objective) -> str:
    return " ".join(filter(None, [obj["topic"], obj["detail"] or obj["facet"]]))


def validate_selection(selection: dict[str, str], coverage: dict[str, list[str]]) -> None:
    allowed = {key for key, ids in coverage.items() if ids}
    if set(selection) != allowed or any(selection[k] not in coverage[k] for k in allowed):
        raise ProviderIssue("Citation selection failed objective-level evidence validation.")


def render(state: ResearchState, selection: dict[str, str], catalog: dict[str, Passage]):
    validate_selection(selection, state["coverage"])
    # A compound live objective may depend on several passages. Keep all approved
    # excerpts in recovery so that the first hit cannot crowd out a cost or risk constraint.
    grouped = {k: list(state.get("support_quotes", {}).get(k, {})) or [i] for k, i in selection.items()}
    ids = list(dict.fromkeys(i for group in grouped.values() for i in group))
    if any(i not in state["evidence"] or i not in catalog for i in ids):
        raise ProviderIssue("Citation selection referenced unavailable evidence.")
    paragraphs = []
    if ids:
        facts = [f"- {catalog[i]['text']} [{i}]" for i in ids]
        paragraphs.append("Evidence\n" + "\n".join(facts))
        tasks = {o["id"]: o for o in state["objectives"]}
        advice_ids = [i for k, group in grouped.items() for i in group
                      if tasks[k]["facet"] in {"budget", "deployment", "recommend"} and catalog[i].get("application")
                      and not excluded(catalog[i]["application"], state.get("exclusions", []))]
        if advice_ids:
            advice = [f"- {catalog[i]['application']} [{i}]" for i in dict.fromkeys(advice_ids)]
            paragraphs.append("Recommendations derived from the evidence\n" + "\n".join(advice))
    return finish(paragraphs, state, ids, catalog), ids


def finish(paragraphs, state, ids, catalog):
    missing = [label(o) if "query" not in o else o["detail"].rstrip(".?!")
               for o in state["objectives"] if o["id"] in state["gaps"]]
    limits = []
    if not ids:
        limits.append("Insufficient evidence to answer this question using the bundled sources.")
    elif missing:
        limits.append("Insufficient evidence to fully address the following objectives.\n" +
                      "\n".join("- " + item + "." for item in missing))
    if any(o["facet"] == "budget" for o in state["objectives"]) or "budget" in state["question"].lower():
        limits.append("The collection supplies no site-specific staffing costs, hardware quotes or savings estimates.")
    if ids:
        limits.append("Coverage is limited to the bundled source collection.")
    if missing and state.get("reason") in {"round_limit", "tool_limit", "provider_limit"}:
        limits.append({"round_limit": "The research round limit was reached.",
                       "tool_limit": "The tool-call limit was reached.",
                       "provider_limit": "The evidence assessment budget was reached."}[state["reason"]])
    limits.extend(state.get("budget_notes", []))
    paragraphs.append("Uncertainty\n" + "\n".join(limits))
    if ids:
        sources = []
        for i in ids:
            p = catalog[i]
            sources.append(f"- [{i}] {p['publisher']}, {p['title']} ({p['locator']}). {p['url']}")
        paragraphs.append("Sources\n" + "\n".join(sources))
    return "\n\n".join(paragraphs)


def synthesis_packet(state: ResearchState) -> dict:
    return {"question": state["question"], "resolved": state["resolved"],
            "advice_requested": any(o["facet"] == "recommend" for o in state["objectives"]),
            "constraints": state["constraints"], "exclusions": state["exclusions"],
            "objectives": {o["id"]: {"need": o["detail"], "incomplete": o["id"] in state["gaps"],
                                    "excerpts": {f"{o['id']}/{pid}": q
                                                 for pid, q in state["support_quotes"][o["id"]].items()}}
                           for o in state["objectives"] if state["support_quotes"].get(o["id"])}}


def render_generated(result: Synthesis, state: ResearchState, catalog: dict[str, Passage]):
    if not 1 <= len(result.statements) <= 10:
        raise ProviderIssue("Synthesis statement count is outside the allowed range.")
    sections = {"finding": [], "interpretation": [], "recommendation": []}
    titles = {"finding": "Findings", "interpretation": "Interpretation",
              "recommendation": "Recommendations derived from the evidence"}
    used, addressed = {}, set()
    named_topics = {topic for p in catalog.values() for topic in p["topics"]
                    if topic.isascii() and topic.isalpha() and topic[0].isupper()}
    for statement in result.statements:
        text = plain(statement.text, 600)
        if statement.kind == "recommendation" and not any(o["facet"] == "recommend" for o in state["objectives"]):
            raise ProviderIssue("Synthesis added unrequested advice.")
        if excluded(text, state["exclusions"]) or not 1 <= len(statement.support) <= 8:
            raise ProviderIssue("Synthesis violated an exclusion or lacked bounded support.")
        ids, quotes = {}, []
        for ref in statement.support:
            objective, _, passage = ref.partition("/")
            quote = state["support_quotes"].get(objective, {}).get(passage)
            if (not quote or passage not in state["evidence"] or passage not in catalog
                    or quote not in catalog[passage]["text"]):
                raise ProviderIssue("Synthesis failed objective-level citation validation.")
            ids[passage] = True
            quotes.append(quote)
            addressed.add(objective)
        support = " ".join(quotes)
        local_terms = support + " " + " ".join(topic for pid in ids for topic in catalog[pid]["topics"])
        # Advice can apply a general finding to a technology explicitly named by the user.
        if statement.kind == "recommendation":
            local_terms += " " + state["question"]
            if any(e["kind"] == "provider_plan" and e["details"].get("context") == "follow_up"
                   for e in state["events"]):
                local_terms += " " + " ".join(str(m.content)[:600] for m in state.get("messages", [])[-4:]
                                               if m.type == "human")
        for name in named_topics:
            pattern = rf"\b{re.escape(name)}\b"
            if re.search(pattern, text, re.I) and not re.search(pattern, local_terms, re.I):
                raise ProviderIssue("Synthesis named a technology absent from its cited evidence.")
        numbers = r"\b\d+(?:[.,]\d+)*%?"
        if set(re.findall(numbers, text)) - set(re.findall(numbers, support)):
            raise ProviderIssue("Synthesis introduced an unsupported numeric value.")
        common = words(text) & words(support)
        if not words(text) or len(common) < min(2, len(words(text))):
            raise ProviderIssue("Synthesis claim lacked matching substantive terms in its excerpts.")
        if (words(text) - words(support)) & {"always", "guarantee", "guaranteed", "eliminate"}:
            raise ProviderIssue("Synthesis introduced an unsupported absolute assertion.")
        sections[statement.kind].append("- " + text + " " + " ".join(f"[{i}]" for i in ids))
        used.update(ids)
    if addressed != {k for k, values in state["coverage"].items() if values}:
        raise ProviderIssue("Synthesis omitted a supported objective.")
    paragraphs = [titles[k] + "\n" + "\n".join(lines) for k, lines in sections.items() if lines]
    return finish(paragraphs, state, list(used), catalog), list(used)
