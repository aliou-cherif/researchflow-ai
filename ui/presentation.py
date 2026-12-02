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


def answer_html(answer, records):
    # Only replace the bibliography when every line will be reproduced by a source card.
    bibliography = {
        f"- [{pid}] {p['publisher']}, {p['title']} ({p['locator']}). {p['url']}"
        for pid, p in records.items()
    }

    def inline(text):
        return re.sub(r"\[([A-Za-z0-9_-]+)\]", lambda m: (
            f'<span class="rf-cite">{m[0]}</span>' if m[1] in records else m[0]), safe(text))

    blocks = []
    for section in answer.split("\n\n"):
        lines = section.splitlines()
        if not lines:
            continue
        if lines[0] == "Sources" and bibliography and set(lines[1:]) == bibliography:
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


def activity(state):
    events = state.get("events", [])
    with st.expander("Research activity"):
        metrics = []
        for field, noun in (("rounds", "round"), ("attempted", "retrieval call"),
                            ("provider_calls", "provider call"), ("evidence", "distinct retrieved passage")):
            if field in state:
                value = state[field] if isinstance(state[field], int) else len(state[field])
                metrics.append(f"{value} {noun}{'' if value == 1 else 's'}")
        if metrics:
            st.caption(" · ".join(metrics))
        for node in ("planner", "researcher", "evaluator", "responder"):
            entries = [e for e in events if e.get("node") == node]
            if not entries:
                continue
            lines = []
            if node == "planner" and state.get("resolved"):
                lines.append("Resolved question · " + state["resolved"])
                for name in ("constraints", "exclusions"):
                    if state.get(name):
                        lines.append(name.title() + " · " + " / ".join(state[name]))
            current_round = None
            for e in entries:
                kind, d = e.get("kind"), e.get("details", {})
                if kind == "node_started":
                    current_round = d.get("round")
                    continue
                line = event_summary(kind, d)
                if line:
                    prefix = f"Round {current_round} · " if current_round else ""
                    lines.append(prefix + line)
            if node == "evaluator":
                lines.extend(coverage_lines(state))
                if "coverage" in state and "gaps" in state:
                    incomplete = set(state["gaps"])
                    supported = sum(bool(ids) and oid not in incomplete for oid, ids in state["coverage"].items())
                    lines.append(f"Objective coverage · {supported} supported · {len(incomplete)} incomplete")
            if node == "responder" and state.get("reason"):
                lines.append("Completion · " + REASONS.get(state["reason"], "Decision recorded"))
            items = "".join(f'<p class="rf-detail">{safe(line)}</p>' for line in lines)
            st.html(f'<section class="rf-stage"><h3>{node.title()}</h3>{items}</section>')
        if events:
            st.caption("Coverage records the evaluator’s judgment on bundled passages. It does not measure factual accuracy.")
            if st.checkbox("Show chronological event log", key="log_" + st.session_state.thread):
                rows = [f'{e.get("node", "")} / {e.get("kind", "")}  {event_summary(e.get("kind"), e.get("details", {}))}'
                        for e in events]
                st.text(SECRET.sub("[credential removed]", "\n".join(rows)))
        else:
            st.caption("This checkpoint has no recorded execution events.")


def render_message(role, content, *, latest=None, catalog=None):
    if role == "user":
        st.html(f'<div class="rf-user"><span class="rf-byline">You</span><p>{safe(content)}</p></div>')
        return
    st.html('<div class="rf-byline">ResearchFlow AI</div>')
    records = cited_records(latest, catalog) if latest is not None else {}
    if latest is not None:
        mode = latest.get("mode")
        color = " rf-fallback" if mode == "degraded-offline" else ""
        st.html(f'<div class="rf-meta"><span class="rf-status{color}">{MODES.get(mode, "Mode unavailable")}</span></div>')
        for message in dict.fromkeys(recovery(e) for e in latest.get("errors", [])):
            st.warning(message)
    st.html(answer_html(content, records))
    if latest is not None:
        if "sources" in latest:
            source_list(records)
        activity(latest)
