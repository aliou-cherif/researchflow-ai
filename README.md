# ResearchFlow AI

ResearchFlow AI helps a reviewer answer a technical question and inspect the evidence behind the answer. Ask a question in the Streamlit workspace, open a cited passage, and follow up in the same conversation. The workspace and CLI run the same four-node LangGraph agent. This project was built for the SuDu AI Engineer Intern assessment.

[Read the technical report (PDF, 2 pages)](docs/technical-report.pdf)

![Empty research workspace with suggested topics, a question composer and an Offline or Groq mode selector](docs/assets/workspace.png)

## Run it locally

**Offline mode is the default.** It runs both retrieval tools as needed and requires no API key, account or paid subscription. From the repository root, create a Python 3.13 virtual environment and install the pinned dependencies.

**Windows PowerShell**

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\launch.bat
```

After setup, double-click **launch.bat** from Explorer. Keep its console open. The launcher opens the browser once the server is listening and prints the same address in the console. If the default port is busy, Streamlit searches for an available port. To stop, press **Ctrl+C** in the console and answer **Y** if Windows asks to terminate the batch job. Saved conversations persist.

For a conventional Windows launch, run the following command and open the local URL printed by Streamlit.

```powershell
.\.venv\Scripts\python.exe -m streamlit run streamlit_app.py
```

**macOS or Linux**

```sh
python3.13 -m venv .venv
./.venv/bin/python -m pip install -r requirements.txt
./.venv/bin/python -m streamlit run streamlit_app.py
```

Open the local URL printed in the terminal. The dependency set and launcher were verified on Windows with CPython 3.13.17. The macOS and Linux instructions have not been exercised on those systems.

## Try a research conversation

1. Ask **“Compare IDS and IPS, explain their advantages, and recommend a deployment strategy for a small enterprise.”** Expand **Research activity** to see which objectives triggered a second search.
2. Ask **“What if the company has a limited budget?”** The answer uses the prior question as context. Expand **Cited passages** for the attributed evidence, publication and source location.
3. Start **New research** to try **“How does DNS caching work?”** or **“What is the orbital period of Kepler-452b?”** The latter illustrates how the agent reports a gap when both tools exhaust the available material.

**Recent research** reopens a saved thread. You can rename it in **Conversation details**, bookmark its `?thread=...` address or resume it by ID after restarting. Opening a thread reads its checkpoint without submitting a new question. Previous turns keep their text and citations. The detailed source cards and activity belong to the latest completed answer.

<details>
<summary>View the follow-up, research activity and cited passages</summary>

**Follow-up in the original conversation**

![Budget follow-up with cited findings about Suricata and NIST guidance, recommendations and cost uncertainties](docs/assets/follow-up.png)

**Conditional research in a completed turn**

![An expanded second-round document search with its query, returned passage IDs and the preceding retry decision](docs/assets/research-activity.png)

**Cited passages on a narrow screen**

<img src="docs/assets/cited-passages.png" width="320" alt="A narrow-screen view of Suricata and NIST summaries, the D-SMB passage identifier and both publication links">

</details>

## How the agent reaches an answer

![LangGraph workflow from Planner through Researcher and Evaluator to Responder. The Evaluator can retry research when evidence is incomplete and budget remains. SQLite saves state by thread.](docs/assets/architecture.png)

| LangGraph node | Observable behavior |
| --- | --- |
| Planner | Resolves the question against recent conversation history, identifies constraints, and chooses objectives, queries and tools. Groq uses a validated structured plan. Offline mode uses deterministic rules. |
| Researcher | Dispatches **Simulated Web Search**, which ranks records in a bundled index by keywords, title and summary, or **Document Retrieval**, which uses BM25 to rank passages from local notes. Each search returns up to three hits. Successful results survive a failure in the other tool. |
| Evaluator | Checks the provenance, relevance and coverage of the retrieved passages. With an uncovered objective and a distinct search available, it routes back to Researcher. Sufficient coverage, exhausted searches or a budget limit lead to Responder. |
| Responder | Produces cited findings, distinguishes recommendations from publisher guidance, and reports evidence gaps. Groq synthesis uses approved evidence IDs and excerpts. The application validates citations and resolves publication details and links from its own catalog. |

Each turn allows up to **three research rounds**, eight objectives, twelve tool calls and five provider calls. SQLite checkpoints retain conversation state by thread. The workspace and CLI share `.runtime/research.sqlite` by default. A turn lock protects concurrent writes. If the database is busy, retry after the other turn finishes. [Graph implementation](agent/graph.py) · [Execution limits](agent/contracts.py)

### Optional Groq mode

To use model-assisted planning, assessment and synthesis, create `.env` from the template **only if you have no local file**. PowerShell can create it safely.

```powershell
if (-not (Test-Path -LiteralPath .env)) { Copy-Item -LiteralPath .env.example -Destination .env }
git check-ignore -v .env
```

On macOS or Linux, use `test -f .env || cp .env.example .env`. Set `GROQ_API_KEY` privately in that file. `GROQ_MODEL` defaults to `openai/gpt-oss-120b`. Select **Groq** in the sidebar for the next question, or pass `--mode groq` to the CLI. The label on the answer reports what actually happened.

| Mode in the trace | Answer produced |
| --- | --- |
| `offline` | Deterministic local answer or evidence gap. |
| `groq` | Accepted Groq synthesis from retrieved evidence. |
| `groq-planned` | Groq planned the research. The local responder reported an evidence gap. |
| `degraded-offline` | The agent finished locally after a credential, provider or validation failure. The activity view identifies the recovery. |

Groq mode sends the question, bounded context (up to four recent messages, 600 characters each) and selected public evidence to the configured provider. Use public questions. SQLite stores conversation data in plaintext. The server binds to loopback, Streamlit usage telemetry is disabled, and Git excludes local credentials and runtime data.

## CLI and tests

In PowerShell, reuse a thread ID across processes to continue a conversation. Use `--trace` to inspect executed queries, result counts and routing. Use `--db PATH` to select a separate SQLite database.

```powershell
$py = '.\.venv\Scripts\python.exe'
$thread = [guid]::NewGuid().ToString()
& $py app.py --mode offline --thread $thread --trace "Compare IDS and IPS, explain their advantages, and recommend a deployment strategy for a small enterprise."
& $py app.py --mode offline --thread $thread --trace "What if the company has a limited budget?"
& $py -m pytest -q
& $py -m pip check
```

On macOS or Linux, run `./.venv/bin/python -m pytest -q` and `./.venv/bin/python -m pip check`. The behavioral suite uses temporary databases and mocked provider responses. It runs without Groq credentials.

## Evidence and limitations

Retrieval is entirely local. The **29 curated entries** comprise eight simulated web records and 21 passages across eight document notes. They cover IDS/IPS, firewalls, zero trust, incident response, DNS, small-business security and AI risk management. The catalog stores original attributed summaries. A supporting excerpt can reproduce wording from a **bundled summary**. Consult the linked publication before quoting the publisher. [Bundled corpus](data/) · [Source verification and authenticated examples](docs/batch-01.5.md)

The corpus cannot answer current pricing questions or cover arbitrary topics. Offline planning recognizes a limited vocabulary. Checking IDs, excerpts and objective coverage helps a reader trace a claim, but a model can still draw an incorrect inference. Future work includes expanding the verified corpus and evaluating claim support across more questions and follow-ups.

## Repository guide

| Location | Contents |
| --- | --- |
| [streamlit_app.py](streamlit_app.py), [ui/](ui/), [launch.bat](launch.bat) | Local workspace, presentation, conversation navigation and Windows launcher. |
| [app.py](app.py), [agent/](agent/) | CLI, LangGraph nodes, retrieval, provider integration and SQLite persistence. |
| [data/](data/), [tests/](tests/) | Searchable source records and behavioral tests. |
| [docs/](docs/), [requirements.txt](requirements.txt) | Development checkpoints, reviewed screenshots and the pinned dependency set. |

For the Windows launch, occupied-port, browser and CLI verification results, see the [delivery checkpoint](docs/batch-03.md).
