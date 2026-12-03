"""Render observable checkpoint data. Only the local catalog can supply active links."""
import re
from html import escape

import streamlit as st

from agent.contracts import SECRET

MODES = {
    "groq": "Groq synthesis",
    "groq-planned": "Groq plan · local evidence-gap response",
    "offline": "Offline · deterministic",
    "degraded-offline": "Offline fallback",
}
TOOLS = {"simulated_web": "Simulated Web Search", "documents": "Document Retrieval"}
REASONS = {
    "covered": "Evidence covers the research objectives",
    "untried_search": "Another search can address an open objective",
    "searches_exhausted": "No distinct searches remain",
    "round_limit": "Research round limit reached",
    "provider_limit": "Provider assessment limit reached",
    "tool_limit": "Retrieval call limit reached",
}
HEADINGS = {"Findings", "Interpretation", "Recommendations derived from the evidence",
            "Evidence", "Uncertainty", "Sources"}
STAGES = {"plan": "planning", "assess": "evidence assessment", "synthesize": "synthesis"}


def safe(value):
    return escape(SECRET.sub("[credential removed]", str(value)))


def recovery(message):
    """Map application failures to display copy without printing arbitrary exceptions."""
    message = str(message).lower()
    if "credentials are missing" in message:
        return "Groq credentials are missing. The local workflow completed this turn."
    if "rate limit" in message or "429" in message:
        return "Groq reached its rate limit. You can continue offline or try Groq later."
    if "timed out" in message:
        return "Groq timed out. Available local evidence was retained."
    if message.startswith(("documents failed", "simulated_web failed")):
        return "A retrieval tool failed. Other successful results remain available."
    if message.startswith(("groq returned http", "groq connection", "groq request failed")):
        return "Groq was unavailable. The workflow continued locally."
    return "The provider output could not be accepted. The workflow continued with local grounding checks."


def message_parts(message):
    if isinstance(message, dict):
        role, content = message.get("type", message.get("role")), message.get("content", "")
    else:
        role, content = getattr(message, "type", ""), getattr(message, "content", "")
    return {"ai": "assistant", "human": "user"}.get(role, role), str(content)


def is_latest(state, messages):
    if len(messages) < 2:
        return False
    return (messages[-2] == ("user", state.get("question"))
            and messages[-1] == ("assistant", state.get("answer"))
            and bool(state.get("answer")))


def cited_records(state, catalog):
    records = {}
    for row in state.get("sources", []):
        pid = row.get("id") if isinstance(row, dict) else row
        if pid in catalog:
            records[pid] = catalog[pid]
    return records


def answer_html(answer, records, *, historical=False):
    # Only replace the bibliography when every line will be reproduced by a source card.
    bibliography = {
        f"- [{pid}] {p['publisher']}, {p['title']} ({p['locator']}). {p['url']}"
        for pid, p in records.items()
    }

    def inline(text):
        def citation(match):
            p = records.get(match[1])
            if p is None:
                return match[0]
            return (f'<a href="{safe(p["url"])}" target="_blank" rel="noopener noreferrer" '
                    f'title="{safe(p["title"])} · {safe(p["locator"])}">'
                    f'<span class="rf-cite">{match[0]}</span></a>')
        return re.sub(r"\[([A-Za-z0-9_-]+)\]", citation, safe(text))

    blocks = []
    for section in answer.split("\n\n"):
        lines = section.splitlines()
        if not lines:
            continue
        if lines[0] == "Sources" and bibliography and set(lines[1:]) == bibliography:
            continue
        if historical and lines[0] == "Sources":
            blocks.append('<details class="rf-archive"><summary>Original bibliography</summary>'
                          + "".join(f"<p>{safe(line)}</p>" for line in lines[1:]) + "</details>")
            continue
        if lines[0] in HEADINGS:
            blocks.append(f"<h3>{safe(lines.pop(0))}</h3>")
        listed = False
        for line in lines:
            bullet = line.startswith("- ")
            if bullet and not listed:
                blocks.append("<ul>")
            elif listed and not bullet:
                blocks.append("</ul>")
            listed = bullet
            blocks.append(f"<li>{inline(line[2:])}</li>" if bullet else f"<p>{inline(line)}</p>")
        if listed:
            blocks.append("</ul>")
    return '<div class="rf-answer">' + "".join(blocks) + "</div>"


def source_list(records):
    with st.expander(f"Cited passages ({len(records)})"):
        if not records:
            st.caption("No catalog passages are attached to this answer.")
        else:
            publications = {p["source_id"] for p in records.values()}
            st.caption(f'{count_label(len(records), "passage")} from {count_label(len(publications), "publication")} in the local collection.')
        for pid, p in records.items():
            st.html(f'<article class="rf-source"><span class="rf-cite">{safe(pid)}</span>'
                    f'<h3>{safe(p["title"])}</h3><div class="rf-dim">{safe(p["publisher"])}'
                    f' · {safe(p["locator"])}</div><p>{safe(p["text"])}</p>'
                    f'<a href="{safe(p["url"])}" target="_blank" rel="noopener noreferrer">'
                    f'{safe(p["url"])}</a></article>')


def coverage_lines(state):
    gaps = set(state.get("gaps", []))
    coverage = state.get("coverage", {})
    lines = []
    for obj in state.get("objectives", []):
        oid = obj.get("id", "")
        ids = coverage.get(oid, [])
        status = ("Incomplete" if oid in gaps else "Supported" if ids else "Coverage unavailable")
        detail = obj.get("detail") or " ".join(filter(None, [obj.get("topic"), obj.get("facet")]))
        lines.append(f'{oid} · {status} — {detail}' + (f' [{", ".join(ids)}]' if ids else ""))
    return lines


def event_summary(kind, d):
    """Render only fields with known public semantics, including in the detailed log."""
    tool = TOOLS.get(d.get("tool"), "Retrieval")
    if kind == "tool_invoked":
        return f'{tool} · {d.get("query", "")}'
    if kind == "tool_result":
        ids = ", ".join(d.get("ids", []))
        return f'{tool} returned {d.get("count", "unknown")} results' + (f" · {ids}" if ids else "")
    if kind == "recoverable_error":
        return recovery(d.get("message", ""))
    if kind == "provider_call":
        return f'Groq request · {STAGES.get(d.get("stage"), "provider")} · {d.get("model", "")}'
    if kind == "provider_plan":
        return f'Plan accepted · {d.get("context", "").replace("_", " ")} · {d.get("history_messages", 0)} prior messages supplied'
    if kind == "provider_assessment":
        return "Provider evidence assessment accepted"
    if kind == "provider_synthesis":
        return f'Synthesis accepted · {d.get("statements", 0)} statements'
    if kind == "coverage":
        return "Open objectives · " + (", ".join(d.get("gaps", [])) or "none")
    if kind == "routing":
        return f'{REASONS.get(d.get("reason"), "Decision recorded")} → {str(d.get("target", "")).title()}'
    if kind == "completed":
        return MODES.get(d.get("mode"), "Response completed")
    if kind in {"objectives", "replanned"}:
        return f'{"Revised plan" if kind == "replanned" else "Plan"} · {len(d.get("objectives", []))} objectives'
    if kind == "excluded_work_removed":
        return f'{d.get("count", 0)} excluded objectives removed'
    return "Stage started" if kind == "node_started" else ""


def count_label(n: int, name: str) -> str:
    return f"{n} {name}{'' if n == 1 else 's'}"


def trace_groups(events: list[dict]) -> list[tuple[dict, list[dict]]]:
    """Use actual start events; an evaluator retry creates another pair of visits."""
    groups = []
    for entry in events:
        if entry.get("kind") == "node_started":
            groups.append((entry, []))
        elif groups and entry.get("node") == groups[-1][0].get("node"):
            groups[-1][1].append(entry)
    return groups


def activity(state):
    events = state.get("events", [])
    with st.expander("Research activity"):
        if not events:
            st.caption("This checkpoint has no recorded execution events.")
            return
        groups = trace_groups(events)
        invoked = sum(e.get("kind") == "tool_invoked" for e in events)
        providers = sum(e.get("kind") == "provider_call" for e in events)
        rounds = {s["details"]["round"] for s, _ in groups if s.get("node") == "researcher" and
                  "round" in s.get("details", {})}
        hits = {pid for e in events if e.get("kind") == "tool_result" for pid in e["details"].get("ids", [])}
        citations = {pid for e in events if e.get("kind") == "completed" for pid in e["details"].get("citations", [])}
        st.caption(" · ".join([count_label(len(rounds), "round"), count_label(invoked, "retrieval call"),
                              count_label(providers, "provider call"), f"{len(hits)} retrieved / {len(citations)} cited passages"]))
        stages = []
        for start, entries in groups:
            node = start["node"]
            round_no = start.get("details", {}).get("round")
            lines, summary = [], ""
            for e in entries:
                kind, d = e.get("kind"), e.get("details", {})
                if kind == "objectives":
                    lines.append("Resolved question · " + d.get("resolved", state.get("resolved", "")))
                    for attr in ("constraints", "exclusions"):
                        if d.get(attr):
                            lines.append(attr.title() + " · " + " / ".join(d[attr]))
                if kind in {"objectives", "replanned"}:
                    summary = count_label(len(d.get("objectives", [])), "objective")
                    for o in d.get("objectives", []):
                        need = o.get("detail") or " ".join(filter(None, [o.get("topic"), o.get("facet")]))
                        lines.append(f'{o.get("id", "")} · {need}')
                    continue
                if kind == "routing":
                    summary = ("Retry → " if d.get("target") == "researcher" else "Continue → ") + str(d.get("target", "")).title()
                elif kind == "completed":
                    summary = count_label(len(d.get("citations", [])), "cited passage")
                line = event_summary(kind, d)
                if line:
                    lines.append((f"Round {round_no} · " if round_no else "") + line)
            if node == "researcher":
                summary = count_label(sum(e.get("kind") == "tool_invoked" for e in entries), "retrieval call")
            if node == "responder" and state.get("reason"):
                lines.append("Completion · " + REASONS.get(state["reason"], "Decision recorded"))
            detail = "".join(f'<p class="rf-detail">{safe(line)}</p>' for line in lines)
            round_text = f'<small>Round {safe(round_no)}</small>' if round_no else ""
            stages.append(f'<li><details><summary><span class="rf-stage-name">{safe(node.title())}</span>'
                          f'{round_text}<span class="rf-outcome">{safe(summary)}</span></summary>'
                          f'<div class="rf-stage-notes">{detail}</div></details></li>')
        if stages:
            st.html('<ol class="rf-timeline" aria-label="Recorded workflow in execution order">'
                    + "".join(stages) + "</ol>")
        if state.get("coverage") and state.get("objectives"):
            rows = "".join(f'<li>{safe(line)}</li>' for line in coverage_lines(state))
            st.html('<details class="rf-coverage"><summary>Objective coverage</summary><ul>'
                    + rows + '</ul></details>')
        if st.checkbox("Show chronological event log", key="log_" + st.session_state.thread):
            rows = [f'{e.get("node", "")} / {e.get("kind", "")}  {event_summary(e.get("kind"), e.get("details", {}))}'
                    for e in events]
            st.text(SECRET.sub("[credential removed]", "\n".join(rows)))


def render_message(role, content, *, latest=None, catalog=None):
    if role == "user":
        st.html(f'<div class="rf-user"><span class="rf-byline">You</span><p>{safe(content)}</p></div>')
        return
    records = cited_records(latest, catalog) if latest is not None else {}
    status = ""
    if latest is not None:
        mode = latest.get("mode")
        color = " rf-fallback" if mode == "degraded-offline" else ""
        status = f'<span class="rf-status{color}">{MODES.get(mode, "Mode unavailable")}</span>'
    st.html(f'<div class="rf-meta"><span class="rf-byline">ResearchFlow AI</span>{status}</div>')
    if latest is not None:
        for message in dict.fromkeys(recovery(e) for e in latest.get("errors", [])):
            st.warning(message)
    st.html(answer_html(content, records, historical=latest is None))
    if latest is not None:
        if "sources" in latest:
            source_list(records)
        activity(latest)
