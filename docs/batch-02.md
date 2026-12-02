# Batch 02 checkpoint

3 December 2026. The Streamlit implementation and tests are committed locally on `main` at `114970e`, following approved core checkpoint `98893c5`.

## Application

| File | Responsibility |
| --- | --- |
| `streamlit_app.py` | Question entry, executable examples, new and resumed threads, requested provider, SQLite restoration and paged history. |
| `ui/presentation.py` | Answer sections, inline passage IDs, source cards, objective coverage, actual mode, recovery messages and chronological activity. |
| `ui/workspace.css`, `.streamlit/config.toml` | Graphite surfaces, teal citations, a serif workspace heading and scoped component styling. The server uses loopback and disables usage telemetry. |
| `tests/test_streamlit.py` | Real Streamlit reruns, session integration and presentation checks against isolated databases. |

The workspace calls the existing synchronous session API once per submitted question. Its busy indicator lasts for that call. The activity panel groups completed events by Planner, Researcher, Evaluator and Responder. It distinguishes attempted retrievals, retrieved IDs, cited passages and provider requests. The backend, corpus, CLI, SQLite schema and grounding rules retain their approved implementations.

A thread ID in the URL supports refresh and restart. Only a matching latest user/assistant pair receives the checkpoint’s detailed metadata. Historical messages retain their original bibliography as text. Active source links come from the bundled catalog. Unrecognized answer sections remain readable. A failed turn can still display the snapshot obtained before submission.

## Executed verification

| Check | Observed result |
| --- | --- |
| `.\.venv\Scripts\python.exe -m pytest -q --tb=short` | **60 passed in 11.31 seconds**, including the 45 existing tests and 15 frontend cases. No live credential was required. |
| `.\.venv\Scripts\python.exe -m pip check` | No broken requirements found. The requirements dry run succeeded with `--no-index` against the existing environment. |
| Local launch | Streamlit 1.68.0 served on `127.0.0.1:8501`. Its health endpoint returned `ok`. The install added 24 pinned distributions and retained `ormsgpack==1.12.2` on CPython 3.13.17. |
| Desktop Edge, offline | An example comparing IDS and IPS returned NIST passage `W-IDPS`. The expanded source card showed its locator, text and original URL. Activity showed the simulated web query, two retrieved IDs, evaluator decision and zero provider calls. |
| Contextual follow-up | The budget question produced a second turn with `W-SURI` and `D-SMB`, a pilot recommendation and an explicit gap on site-specific costs. Earlier messages were separately accessible. |
| CLI compatibility | The full small-enterprise deployment question used both retrieval tools, four searches in two rounds and five cited passages. The evaluator routed to Researcher, then Responder. |
| Authenticated Streamlit AppTest, one public question | “What is a firewall?” produced `groq` mode, one round, one retrieval and three provider requests. Planning, assessment and synthesis were accepted. The answer described policy-based filtering across network boundaries and cited NIST `W-FW`. No recovery errors occurred. A rerun preserved the exact checkpoint. |
| Restoration and failures | AppTest restored a two-turn thread in a fresh session, resumed by ID, isolated a new thread and exercised insufficient evidence, missing credentials, oversized input and a real SQLite writer lock. |

During testing, Streamlit’s character limit truncated oversized pasted input before application validation. The workspace now validates the complete submission before research, and a regression test checks that oversized questions create no checkpoint.

## Visual inspection and remaining work

Four desktop captures from the first inspection are available locally under `.runtime/batch02-review/`: `desktop-empty.png`, `desktop-answer.png`, `desktop-source.png` and `desktop-activity.png`. They are ignored by Git. The desktop review led to a darker label on the primary button and corrected singular counts. Computer Use was stopped before the final visual pass. Narrow layouts, the latest styling, and browser-rendered restoration, insufficient-evidence and fallback states still need visual confirmation. AppTest covers the behavior of these conversation and recovery states. A fresh virtual-environment install was not repeated in this batch.

Resume from the repository root using the following commands. Keep the same SQLite database and reopen the bookmarked thread URL to continue a saved conversation.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m streamlit run streamlit_app.py
```

After visual sign-off, the remaining assessment deliverables are the short technical write-up with architecture diagram, the recorded demonstration and authorized GitHub publication.
