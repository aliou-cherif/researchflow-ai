"""An answer is assembled exclusively from catalog text whose scope passed evaluation."""
from .llm import ProviderIssue
from .state import Objective, Passage, ResearchState


def label(obj: Objective) -> str:
    return " ".join(filter(None, [obj["topic"], obj["detail"] or obj["facet"]]))


def validate_selection(selection: dict[str, str], coverage: dict[str, list[str]]) -> None:
    allowed = {key for key, ids in coverage.items() if ids}
    if set(selection) != allowed or any(selection[k] not in coverage[k] for k in allowed):
        raise ProviderIssue("Citation selection failed objective-level evidence validation.")


def render(state: ResearchState, selection: dict[str, str], catalog: dict[str, Passage]) -> str:
    validate_selection(selection, state["coverage"])
    ids = list(dict.fromkeys(selection.values()))
    if any(i not in state["evidence"] or i not in catalog for i in ids):
        raise ProviderIssue("Citation selection referenced unavailable evidence.")
    paragraphs = []
    if ids:
        facts = [f"- {catalog[i]['text']} [{i}]" for i in ids]
        paragraphs.append("Evidence\n" + "\n".join(facts))
        tasks = {o["id"]: o for o in state["objectives"]}
        advice_ids = [i for k, i in selection.items()
                      if tasks[k]["facet"] in {"budget", "deployment"} and catalog[i].get("application")]
        if advice_ids:
            advice = [f"- {catalog[i]['application']} [{i}]" for i in dict.fromkeys(advice_ids)]
            paragraphs.append("Recommendations derived from the evidence\n" + "\n".join(advice))
    missing = [label(o) for o in state["objectives"] if o["id"] in state["gaps"]]
    limits = []
    if not ids:
        limits.append("Insufficient evidence to answer this question using the bundled sources.")
    elif missing:
        limits.append("Insufficient evidence for " + ", ".join(missing) + ".")
    if any(o["facet"] == "budget" for o in state["objectives"]):
        limits.append("The collection supplies no site-specific staffing costs, hardware quotes or savings estimates.")
    if ids:
        limits.append("Coverage is limited to the bundled source collection.")
    paragraphs.append("Uncertainty\n" + " ".join(limits))
    if ids:
        sources = []
        for i in ids:
            p = catalog[i]
            sources.append(f"- [{i}] {p['publisher']}, {p['title']} ({p['locator']}). {p['url']}")
        paragraphs.append("Sources\n" + "\n".join(sources))
    return "\n\n".join(paragraphs)
