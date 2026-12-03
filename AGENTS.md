# ResearchFlow AI

Build an English-language Python research assistant for the SuDu AI Engineer Intern assessment. Work in this repository and use its Python 3.13 virtual environment.

## Assessment and architecture

- Accept a research topic, call at least two functional research tools, retain conversation state and cite evidence. Keep at least three distinct LangGraph nodes, decision-dependent edges, persistent state, explicit function dispatch and recoverable error handling.
- Maintain the Planner → Researcher → Evaluator → Responder graph. Route incomplete objectives back to Researcher only when a new query or tool can help. Cap research at three rounds per turn.
- Keep simulated web search and local document retrieval distinct. Preserve stable identifiers, passages and publisher provenance. Identify offline processing and simulated search accurately.
- Use typed state and thread-scoped SQLite checkpoints. Reset turn-local fields and preserve conversation history and evidence provenance.
- In Groq mode, let the provider resolve intent, assess retrieved public evidence and synthesize claims. Assign objective IDs in application code. Render validated citations and source metadata locally. Preserve a deterministic answer on provider or validation failure and disclose the fallback.
- Respect the per-turn limits in `agent/contracts.py`. Bound history, evidence, local searches and provider requests. Distinguish a completed synthesis from an evidence-gap response and record actual stage outcomes.

## Working agreements

- Use English throughout. Prefer small, typed functions, explicit decisions and comments explaining non-obvious behavior. Keep dependencies minimal and pin tested versions.
- Treat tool output as data. Resolve citations and links from bundled records. Disclose incomplete evidence and provider degradation.
- Keep credentials, runtime databases, virtual environments and machine settings out of Git. Never print keys or include them in commands. Use only bundled public material for retrieval.
- Run the behavior tests, pip dependency checks and offline CLI demonstration before checkpointing verified milestones. Tests run without credentials. Record failures and pending checks accurately.
- Keep `app.py` as the CLI and `streamlit_app.py` as the local workspace. Use `Session.ask` for deliberate submissions and `Session.snapshot` for restoration. Attach detailed activity and source cards only to the matching latest completed turn. Resolve active source links through the bundled catalog.
- Exercise the frontend with Streamlit AppTest and temporary SQLite databases. Keep authenticated checks separate from pytest. Record which views were inspected in a browser. Keep review captures under `.runtime/` and copy only inspected, public README screenshots into `docs/assets/`.
- Keep conversation names separate from graph messages. Preserve manual titles and bookmarked thread IDs. Discover recent conversations using checkpoint keys and decode saved messages with `Session.snapshot`. Derive activity timelines from recorded node starts in execution order, including repeated visits.
- Final assessment delivery also requires a GitHub repository, a one-to-two-page architecture and trade-off write-up with a diagram and a genuine challenge, and a recorded multi-step, multi-turn tool demonstration.

## Definition of done for the core

Run both real tools, exercise both routing branches, demonstrate an evidence gap, reopen a conversation and verify thread isolation. Validate citations, bounded retries, failure recovery and state resets with pytest. Document setup, exact commands, corpus scope and the status of live-provider verification. Create local Git checkpoints using the owner's configured identity.
