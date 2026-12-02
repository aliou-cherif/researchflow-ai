# ResearchFlow AI

ResearchFlow is a Python research assistant for the SuDu AI Engineer Intern assessment. It searches a small collection of public technical sources, checks whether the evidence covers the question, and returns cited findings and recommendations. The command-line interface runs the same four-node LangGraph workflow in both modes. Offline mode is deterministic and needs no account.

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

## Optional Groq planning

Offline is the default. To enable Groq, create the local file if needed and verify the ignore rule.

```powershell
if (-not (Test-Path -LiteralPath .env)) { Copy-Item -LiteralPath .env.example -Destination .env }
git check-ignore -v .env
```

Enter the credential privately in the local `.env` file. The model defaults to `openai/gpt-oss-120b`. Set `GROQ_MODEL=openai/gpt-oss-20b` to select the smaller model. Environment variables take precedence. Groq lists both models and documents strict JSON-schema support for them. [Model directory](https://console.groq.com/docs/models) · [Structured outputs](https://console.groq.com/docs/structured-outputs)

```powershell
& $py app.py --mode groq --thread live-check --trace "What is a firewall?"
```

A successful one-call smoke test shows `Mode: groq` and a `provider_plan` event containing the model name. `degraded-offline` means a local fallback handled a configuration, provider or validation failure. The CLI also prints the reason. A successful CLI exit in degraded mode only verifies fallback.

The provider receives the resolved public research question and its objectives. An optional second request ranks already eligible passages when an objective has several candidates. The application validates every tool name, objective assignment and citation choice. It renders facts, advice and links from the bundled catalog. SDK requests have a 20-second timeout and no automatic retries.

## Workflow and state

| Node | Decision and output |
| --- | --- |
| Planner | Resolves English follow-ups against the thread's recent question and subjects. Splits compound requests into subject and aspect objectives. In offline mode it combines first-round queries by tool. Groq can choose the initial queries and tools within the same validated objectives. |
| Researcher | Dispatches functions by name. The simulated web index weights publication keywords, titles and summaries. Document retrieval uses BM25 over attributed passages and their curated subject and aspect terms. Each returns up to three hits with scores. |
| Evaluator | Checks each objective against retrieved catalog entries. A missing objective can trigger an alternate tool or a narrower query. It stops when coverage is sufficient, all candidate searches have been tried or three research rounds have executed. |
| Responder | Selects an eligible passage per covered objective. It emits catalog-backed inline citations, separates application recommendations from factual summaries and names remaining evidence gaps. |

SQLite persists the graph after each step. The default database is `.runtime/research.sqlite`. Pass `--db PATH` to choose another file. The same database and thread ID resume the conversation. Only completed turns append user and assistant messages. At the next turn the planner resets searches, evidence, decisions, errors and events. Earlier checkpoint snapshots retain the associated passages, queries, scores and URLs. A small adjacent SQLite lock database serializes whole turns across local processes and prevents conflicting updates. A competing invocation may report a busy database and can be retried. [LangGraph persistence](https://docs.langchain.com/oss/python/langgraph/persistence)

## Sources and limits

The corpus contains six simulated web records and five passages from three local notes. Seven underlying publications or documentation resources cover IDS/IPS, firewalls, network security, zero trust, incident response, small-business cybersecurity and AI risk management. Each catalog entry has a stable evidence ID, source ID, publisher, original URL and location. Multiple citations can identify different passages from one publication. [Source verification and checkpoint](docs/batch-01.md)

The retrievers search only bundled data. Rule-based planning recognizes a limited vocabulary and common follow-up forms. Lexical overlap and manually reviewed topic tags cannot establish semantic entailment for arbitrary questions. Passage selection and application-authored recommendations constrain what the assistant can say. The collection lacks current product pricing, site measurements and broad general knowledge.

Use public research questions. SQLite stores conversation text and evidence locally in plaintext. Groq mode sends public query context to Groq. LangSmith tracing is disabled during each turn. The virtual environments, secret configuration and runtime databases are excluded from Git.

## Project layout

`app.py` is the CLI. `agent/` contains the graph, planning, tools, provider and persistence. `data/` holds the curated records. `tests/` covers real retrieval, routing, state, citations and provider behavior. The Batch 01 checkpoint includes the full file inventory and verification results. [Checkpoint report](docs/batch-01.md)
