# ResearchFlow AI

ResearchFlow is a Python research assistant for the SuDu AI Engineer Intern assessment. Its Streamlit workspace and CLI use the same four-node LangGraph workflow to search public technical sources, check coverage and return cited answers. Offline mode is deterministic and needs no account.

## Set up on Windows

From the repository root, use PowerShell and Python 3.13. The tested interpreter is CPython 3.13.17. The lock file includes the runtime, test runner and their dependencies.

```powershell
py -3.13 -m venv .venv
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install -r requirements.txt
& $py -m pip check
& $py -m pytest -q
```

Using the interpreter directly works without activating the environment. For an existing checkout with a configured environment, begin with the `$py` assignment.

## Open the research workspace

From the repository root, run the following command and open the local address printed in the terminal.

```powershell
.\.venv\Scripts\python.exe -m streamlit run streamlit_app.py
```

The default address is `http://127.0.0.1:8501`. Select a suggested question or type your own. For a multi-step example, ask “Compare IDS and IPS, explain their advantages, and recommend a deployment strategy for a small enterprise.” Then ask “What if the company has a limited budget?”

Open an inline citation to visit the original publication, or expand **Cited passages** to read the attributed text and section. **Research activity** lists each recorded node visit in execution order. Expand a Researcher or Evaluator visit to inspect the search or decision for that round. The sidebar selects the mode for the next submission. The latest answer shows its actual mode.

**New research** starts a separate thread. The first question supplies its initial title. Use **Conversation details → Save title** to rename it. **Recent research** switches between saved threads without executing research. A bookmarked `?thread=...` address continues to work after renaming or restarting the app. For an older thread outside the recent list, enter its ID in **Conversation details → Resume**. The CLI and workspace share `.runtime/research.sqlite` by default.

The preceding exchange stays visible above a follow-up. Earlier exchanges retain their original text and bibliography in the archive. Detailed source cards and recorded activity belong to the latest matching completed turn.

Groq mode sends the question, bounded history and selected evidence to the provider. Its configuration indicator reports local credential presence. Use public questions and keep the local database private. Offline mode uses the bundled corpus. The server binds to loopback and Streamlit usage telemetry is disabled. [Batch 02.5 application verification](docs/batch-02.5.md)

## Run the offline demonstration

The following commands start three separate processes. The first two use one thread and database. A fresh thread ID makes the demonstration repeatable without deleting previous conversations.

```powershell
$py = '.\.venv\Scripts\python.exe'
$thread = [guid]::NewGuid().ToString()
& $py app.py --thread $thread --trace "Compare IDS and IPS, explain their advantages, and recommend a deployment strategy for a small enterprise."
& $py app.py --thread $thread --trace "What if the company has a limited budget?"
& $py app.py --thread astronomy --trace "What is the orbital period of Kepler-452b?"
```

Look for a document search for `IDS advantages` in the second research round of the first answer. The follow-up restores four total messages, retrieves the Suricata and small-business sources and describes budget trade-offs. The astronomy example attempts both tools, finds no evidence and returns no citations. The trace contains the executed queries, counts, identifiers, routing decisions and recoverable errors. To exercise the three-round cap, run the following question.

```powershell
& $py app.py --thread limit --trace "Recommend a zero trust deployment"
```

## Optional Groq planning and synthesis

Offline is the default. To enable Groq, create the local file if needed and verify the ignore rule.

```powershell
if (-not (Test-Path -LiteralPath .env)) { Copy-Item -LiteralPath .env.example -Destination .env }
git check-ignore -v .env
```

Enter the credential privately in the local `.env` file. The model defaults to `openai/gpt-oss-120b`. Set `GROQ_MODEL=openai/gpt-oss-20b` to select the smaller model. Environment variables take precedence. Groq lists both models and documents strict JSON-schema support for them. [Model directory](https://console.groq.com/docs/models) · [Structured outputs](https://console.groq.com/docs/structured-outputs)

```powershell
& $py app.py --mode groq --thread live-check --trace "What is a firewall?"
```

A supported live answer shows `Mode: groq`, a `provider_plan` event, accepted evidence assessment and `provider_synthesis`. An unsupported question can finish in `groq-planned` mode with an evidence gap. In `degraded-offline` mode the CLI prints the validation or provider failure that led to the deterministic answer.

Groq interprets the question and up to four recent user/assistant messages, proposes research objectives and searches, assesses retrieved excerpts, and writes cited findings and recommendations. The application assigns objective IDs and checks both evidence and synthesis. Each SDK request has a 30-second timeout with automatic retries disabled. The maximum per turn is eight objectives, twelve local tool calls, three research rounds and five provider calls.

## Workflow and state

| Node | Decision and output |
| --- | --- |
| Planner | Groq resolves references, distinguishes follow-ups from new topics, identifies constraints and proposes natural-language objectives and tool queries. The offline planner uses subject aliases, corpus terms and requested aspects. |
| Researcher | Dispatches functions by name. The simulated web index weights publication keywords, titles and summaries. Document retrieval uses BM25 over attributed passages and their curated subject and aspect terms. Each returns up to three hits with scores. |
| Evaluator | Filters candidates by provenance, scope and lexical relevance. In live mode Groq judges whether candidate excerpts fully, partly or insufficiently support each objective. Uncovered objectives can trigger alternate queries or tools within the turn budget. |
| Responder | Groq writes statements from approved excerpts. The application validates their citations, renders publisher metadata and identifies gaps. Offline processing and failed synthesis use the deterministic grounded renderer. |

SQLite persists the graph after each step. The default database is `.runtime/research.sqlite`. Pass `--db PATH` to choose another file. The same database and thread ID resume the conversation. Only completed turns append user and assistant messages. At the next turn the planner resets searches, evidence, decisions, errors and events. Earlier checkpoint snapshots retain the associated passages, queries, scores and URLs. A small adjacent SQLite lock database serializes whole turns across local processes and prevents conflicting updates. A competing invocation may report a busy database and can be retried. [LangGraph persistence](https://docs.langchain.com/oss/python/langgraph/persistence)

## Sources and limits

The corpus contains eight simulated web records and 21 passages across eight local notes. It covers IDS/IPS, firewalls, DNS, zero trust, incident response, small-business cybersecurity, AI systems and AI risk management. Each entry has a stable evidence ID, source ID, publisher, original URL and location. Multiple citations can refer to different passages of one publication. [Source verification and live examples](docs/batch-01.5.md)

The retrievers search bundled data. Offline planning recognizes a limited vocabulary and common follow-up forms. Live claims undergo citation, scope and grounding checks. Related words or a valid citation can still accompany an incorrect inference. The collection lacks current product prices, site measurements and broad general knowledge.

Use public research questions. SQLite stores conversation text and evidence locally in plaintext. Groq mode sends public query context to Groq. LangSmith tracing is disabled during each turn. The virtual environments, secret configuration and runtime databases are excluded from Git.

## Project layout

`app.py` is the CLI. `agent/` contains the graph, planning, tools, provider and persistence. `data/` holds the curated records. `tests/` covers real retrieval, routing, state, citations and provider behavior. For an interface, use `session.ask(question, thread_id)` to execute a turn and `session.snapshot(thread_id)` to restore the latest state and message history. [Batch 01 foundation](docs/batch-01.md) · [Batch 01.5 integration contract](docs/batch-01.5.md)
