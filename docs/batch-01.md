# Batch 01 checkpoint

3 December 2026, Malaysia time. The offline core passed the behavior suite in two Windows Python environments. Live account access remains pending credential configuration.

## Implemented and executed

The CLI runs a persistent LangGraph StateGraph with four nodes. Both tools operate on the bundled public corpus. The optional Groq SDK path produces structured search decisions and can rank competing evidence. The application renders citations and recommendation text locally. The repository includes the environment template, dependency lock, working agreements, setup guide and automated tests.

```text
START -> planner -> researcher -> evaluator
                       ^             |
                       |             +-- covered, exhausted or at round 3 -> responder -> END
                       +---------------- missing objective with untried search
```

The evaluator uses per-objective passage coverage. Offline planning combines first-round terms by index, then retries specific gaps. Each tool invocation records the query and either its results or a recoverable error. The graph preserves earlier successful hits across rounds. Traces describe application decisions and contain no private model reasoning.

## Directory inventory

```text
researchflow-ai/
  .env.example
  .gitignore
  AGENTS.md
  README.md
  app.py
  requirements.txt
  agent/
    __init__.py
    graph.py
    llm.py
    nodes.py
    persistence.py
    planning.py
    response.py
    state.py
    tools.py
  data/
    web_index.json
    documents/
      ai-governance.json
      idps.json
      small-business.json
  docs/
    batch-01.md
  tests/
    test_corpus.py
    test_provider.py
    test_workflow.py
```

Ignored working files include `.env`, `.venv/`, `.runtime/` and Python/pytest caches. The actual demonstration checkpoint database is `.runtime/batch01.sqlite`. Its `assessment` thread contains the two requested turns. The clean reproduction environment is under `.runtime/repro-venv/`.

## Environment and verification

| Component | Tested version |
| --- | --- |
| Python / pip | 3.13.17 / 26.2.2 |
| Git for Windows | 2.56.1.windows.1 |
| SQLite runtime / LangGraph | 3.50.4 / 1.2.25 |
| LangGraph checkpoint / SQLite backend | 4.3.2 / 3.1.3 |
| Groq SDK / Pydantic | 1.7.0 / 2.14.4 |
| langchain-core / python-dotenv | 1.8.5 / 1.2.4 |
| pytest / ormsgpack | 9.2.0 / 1.12.2 |

All installed application and test distributions are pinned in the lock file. Streamlit belongs to the frontend batch. [Full dependency versions](../requirements.txt)

From PowerShell at the repository root, the release checks were:

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m pip check
& $py -c "from langgraph.graph import StateGraph; from langgraph.checkpoint.sqlite import SqliteSaver; from groq import Groq; from dotenv import dotenv_values; import pytest, sqlite3, sys; print(sys.version.split()[0], sqlite3.sqlite_version, 'core imports OK')"
& $py -m pytest -q
```

The import command printed `3.13.17 3.50.4 core imports OK`. Pip reported `No broken requirements found.` The final primary run reported **25 passed in 4.25s**. The second environment independently installed the pinned set, passed its dependency check and reported **25 passed in 4.40s** on the final suite.

```powershell
py -3.13 -m venv .runtime\repro-venv
$cleanPy = '.\.runtime\repro-venv\Scripts\python.exe'
& $cleanPy -m pip install -r requirements.txt
& $cleanPy -m pip check
& $cleanPy -m pytest -q
```

Tests cover real dispatch and result counts, both conditional branches, bounded retries, unsupported and mixed queries, partial tool failure, SQLite restart, historical provenance, thread isolation, message counts, transient resets, contention, invalid input and credentials. Provider tests use the installed SDK with an in-memory HTTP transport. They exercise successful plans and selections, timeouts, connection failures, HTTP 401/429/503, malformed output, invalid tools and invalid citation choices. Corpus tests exercise ranking on both indexes. Grounding tests also alter tool-supplied text and URLs and verify that the answer still uses catalog records.

## Offline demonstration

| Turn | Measured behavior | Answer |
| --- | --- | --- |
| Compare IDS and IPS for a small enterprise | Seven objectives, three actual tool calls over two rounds, five cited passages and two persisted messages | Contrasted alerting with inline blocking, covered passive visibility and false blocking, and recommended a monitored pilot at a critical boundary with an assigned reviewer. |
| What if the company has a limited budget? | New CLI process, same thread, three budget objectives, two calls, one round, four persisted messages | Connected the previous IDS/IPS decision to Suricata licensing, staff time and asset priority. Cited W-SURI and D-SMB and disclosed the absence of site-specific prices. |
| Orbital period of Kepler-452b | Web index and document index each returned zero hits, then the evaluator stopped after two rounds | Explicit insufficient-evidence answer and zero citations. |
| Recommend a zero trust deployment | Three rounds, final decision `round_limit` | The collection contains a zero-trust overview. It supplied insufficient deployment evidence for this request. |

In the first research round the simulated web query returned two records and BM25 returned three passages. The evaluator found no passage covering passive IDS advantages. Its next document query, `IDS advantages`, retrieved `D-PASSIVE`. This added the missing evidence and completed all seven objectives.

The README contains copyable commands for each case, including fresh thread creation and the optional live smoke command. [Reproduce the demonstrations](../README.md#run-the-offline-demonstration)

## Source verification

The original publisher pages or PDFs below were opened during Batch 01. The bundled prose consists of short attributed summaries. Advice in an `application` field is project-authored. The application searches its snapshot and does not revalidate these URLs at runtime.

| Underlying work | Material checked |
| --- | --- |
| NIST SP 800-94 (2007) | IDS/IPS roles, passive and inline placement, tuning and testing. The publication page also records retirement of the revision draft. [Publication](https://csrc.nist.gov/pubs/sp/800/94/final) · [Sections 2, 4.2.2, 4.3.4 and 4.4.1](https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-94.pdf) |
| NIST SP 800-41 Rev. 1 (2009) | Firewall policy and control of network traffic. [Publication abstract](https://csrc.nist.gov/pubs/sp/800/41/r1/final) |
| NIST SP 800-207 (2020) | Resource-centric access and the limits of trust based on network location. [NIST publication](https://www.nist.gov/publications/zero-trust-architecture) |
| NIST SP 800-61 Rev. 3 (2025) | Incident response within risk management and the CSF. [Publication abstract](https://csrc.nist.gov/pubs/sp/800/61/r3/final) |
| NIST AI RMF 1.0 (2023) | Four core functions, lifecycle and tailoring. The record identifies the edition being summarized. [AI RMF Core, section 5](https://airc.nist.gov/airmf-resources/airmf/5-sec-core/) |
| NIST SP 1300 (2024) | Small-business asset inventory, risk priorities and staffing considerations. [Govern and Identify](https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.1300.pdf) |
| OISF Suricata documentation | Project capabilities and GPL licensing. The source is the project's rolling documentation. [Project overview and license](https://docs.suricata.io/en/latest/what-is-suricata.html) |

## Provider verification

Groq's public directory listed `openai/gpt-oss-120b` and `openai/gpt-oss-20b`. Its documentation described strict JSON schemas on both. Installed SDK imports and the completion method's `response_format` parameter were checked locally. The CLI smoke command encountered missing credentials and returned `degraded-offline` with a cited answer. No authenticated request was executed. Entitlement, live latency and planning quality on the owner's account remain unverified. [Groq model directory](https://console.groq.com/docs/models) · [Groq structured outputs](https://console.groq.com/docs/structured-outputs)

## Engineering decisions and limitations

- **Dependency compatibility.** Pip initially selected ormsgpack 1.13.1. Dependency resolution succeeded, but Windows Application Control blocked its native extension at import. Version 1.12.2 satisfied LangGraph's dependency constraints and imported under the existing controls. The clean install reproduced this result.
- **Retrieval coverage.** Independent first-round calls for similar objectives returned duplicate hits. Combining terms by index reduced these calls. The three-hit limit can omit a useful passage, so the evaluator tracks missing objectives and requests a narrower query.
- **Grounding.** A valid identifier can still support the wrong part of a question. A selection must come from that objective's eligible retrieved passages. Displayed claims, locators and links come from the catalog. Human tagging and lexical checks can miss nuance, negation and paraphrases.
- **Persistence.** The CLI appends each user/assistant pair at completion and stores turn-level evidence in LangGraph checkpoint history. A second SQLite file guards the full turn against simultaneous writers. A local database supports one active turn at a time, and checkpoints grow with use.
- **Scope.** The offline planner recognizes common subjects, compound requests and short follow-ups against recent context. It can miss distant references and unfamiliar phrasing. Local notes use JSON to keep passages, locators and stable identifiers together. Public source material includes older NIST guidance. Deployment advice is qualitative.
- **Local ownership.** The sandbox and the project owner had different Windows identities. The sandbox-created `.git` directory was assigned to the owner's Windows account. The supplied author identity was configured only in this repository.

## Repository and handoff

The foundation commit is `2f77ed4`, the four-node implementation and initial tests are `511005e`, and the final verified planning and grounding changes are `48b6ad4`. The documentation checkpoint follows these commits on local `main`. Inspect the final commit and working tree with the following commands.

```powershell
git log -4 --oneline
git status --short --branch
git remote -v
git check-ignore -v .env .runtime/batch01.sqlite .venv/Scripts/python.exe
```

For the next batch, first verify one authenticated Groq request once the owner configures the ignored credential file. The remaining assessment deliverables are the Streamlit interface, final one-to-two-page technical write-up and architecture diagram, recorded multi-turn tool demonstration, and authorized GitHub publication. Cloud deployment, authentication and live web search remain outside Batch 01.
