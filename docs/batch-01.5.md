# Batch 01.5 checkpoint

3 December 2026, Malaysia time. Development started on local `main` at `b5b3d33`. The core, corpus and behavior tests are checkpointed at `0afce99`. Follow-up planning and evidence-preserving recovery are checkpointed at `ccca3a1`. The documentation commit follows them on the same branch.

## Architecture and behavior

| Stage | Batch 01 | Batch 01.5 |
| --- | --- | --- |
| Planner | Application rules determined objectives. Groq selected the tool and query for each ID. | Groq receives the current question and bounded recent user and assistant messages. It resolves intent, proposes independently researchable needs, selects queries and records constraints and exclusions. The application validates the plan, removes excluded work and assigns sequential IDs within the turn. |
| Researcher | Two local indexes, explicit dispatch and a three-round loop. | The same weighted simulated web index and BM25 document retriever operate on a larger corpus. A global call budget covers initial searches, retries and failures. Catalog records supply stored metadata. |
| Evaluator | Topic/facet tags and lexical matches decided coverage. | In live mode lexical and curated scope checks nominate retrieved candidates. A strict schema gives each objective its own allowed passage IDs. Groq judges full, partial or missing support. The application validates every choice, retains the exact catalog excerpts and retries gaps when a new search can help. An unchanged candidate set reuses its assessment. |
| Responder | The model could select a passage. Application code assembled the prose. | Groq writes original factual statements, interpretations and justified recommendations from approved excerpts. Each statement carries application-verifiable objective/passage references. The application renders inline citations, source metadata and gaps. |

The compiled StateGraph still runs Planner → Researcher → Evaluator, then routes to Researcher or Responder. The SQLite checkpointer, thread IDs and local writer lock retain their original roles. Each completed turn appends one user/assistant pair. Offline planning uses the existing aliases plus subject labels from the corpus, removes explicit negative clauses before matching positive aspects and recognizes common references to earlier turns.

## Bounds and recovery

| Resource | Limit and rationale |
| --- | --- |
| Question and history | 2,000 characters per input. The planner sees at most four prior messages of 600 characters each, with the source appendix removed. This permits two recent exchanges while bounding cost and exposure. |
| Plan | 1–8 validated objectives, one proposed initial tool and a query of at most 160 characters per objective. At most eight model-supplied constraints and exclusions combined. Oversized live plans trigger fallback. An offline overflow is capped and disclosed. |
| Retrieval | Up to 12 actual calls over at most three rounds, including failed calls. Each tool returns up to three hits. New attempts use a different tool or refined terms. |
| Model evidence | Up to five candidates per objective and 12 distinct passages per assessment. Round-robin allocation gives each objective access to candidates. Each excerpt is at most 480 characters. Up to three approved passages per objective reach synthesis. |
| Provider | At most five requests per turn: one plan, at most one assessment per round, and one reserved synthesis request. No assessment runs with zero candidates. No synthesis runs without approved evidence. SDK timeout is 30 seconds, retries are disabled, and completion limits are 1,200 / 850 / 1,800 tokens respectively. |
| Answer | Up to ten generated statements, 600 characters and eight support references per statement. Trusted source lists and application-generated coverage notes are added after validation. |

Planning failures use the deterministic planner. Assessment failures re-evaluate the current retrieved hits under the offline support rules. A rejected or unavailable synthesis returns the deterministic renderer, preserving complementary approved passages for a compound objective. Tool errors preserve independent successful hits. The CLI reports provider degradation explicitly.

## Grounding and remaining risks

Only known, positively ranked, retrieved passage IDs can enter the evidence pool. The structured assessment schema restricts each objective to its own candidates. Synthesis receives the approved excerpt text and may cite only an allowed objective/passage pair. Both schema constraints and application checks run. URLs, publisher names in the bibliography, locators and citation formatting come from the local catalog.

The renderer checks objective coverage, quote provenance, exclusions, link/markup injection, novel numeric values, substantive term overlap and certain absolute assertions. It checks whether named technologies have local support in the statement's cited material. A recommendation may apply a general finding to a technology the user explicitly discussed. The application distinguishes advice from publisher findings.

These safeguards cannot prove entailment. Two sentences can share technical terms while disagreeing about causality or scope. A high-level access-control or monitoring distinction can be sound while a site-specific recommendation still needs local judgment. The lexical candidate filter can miss paraphrases. Groq may misinterpret an ambiguous constraint, and long-range references can fall outside the history window. The corpus contains historical editions and lacks current market prices, local traffic measurements and broad general knowledge.

## Corpus and source verification

The corpus grew from 11 to 29 records: eight simulated web records and 21 passages across eight JSON documents. The technical records contain original attributed summaries. Runtime retrieval stays offline. New subject labels do not create new tools. The following publisher materials were opened and checked during this batch.

| Material | Verified coverage |
| --- | --- |
| DNS and network fundamentals | RFC 1034 sections 2–4 cover the distributed name system, zones, recursive and iterative resolution, caching and TTL. The notes address foundational behavior; later protocol extensions are outside this collection. [RFC Editor](https://www.rfc-editor.org/rfc/rfc1034) |
| Firewalls | Packet filtering, connection state and default-deny policy in sections 2.1.1, 2.1.2 and 4 of the 2009 revision. [NIST SP 800-41 Rev. 1](https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-41r1.pdf) |
| Zero trust | Per-session decisions, changing policy inputs, the policy engine and administrator in sections 2.1 and 3. [NIST SP 800-207](https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-207.pdf) |
| Incident response | Triage, restoration-asset integrity and organizational learning in the 2025 revision. [NIST SP 800-61 Rev. 3](https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-61r3.pdf) |
| AI and AI risk | The framework's AI system definition, representative test conditions and independent assessment. [NIST AI RMF 1.0](https://nvlpubs.nist.gov/nistpubs/ai/NIST.AI.100-1.pdf) |
| IDS/IPS | Detection errors and sensitivity trade-offs, sensor placement and observation before blocking. Suricata's publisher describes commercial use under its GPL license. [NIST SP 800-94](https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-94.pdf) · [Suricata documentation](https://docs.suricata.io/en/latest/what-is-suricata.html) |

The earlier checkpoint records verification of the unchanged source material, including the small-business guide. [Batch 01 source register](batch-01.md#source-verification)

## Automated and offline verification

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pip check
.\.runtime\repro-venv\Scripts\python.exe -m pytest -q
```

**45 tests passed in 5.65 seconds** in the project environment, and **45 passed in 6.70 seconds** in the previously installed clean pinned environment. Pip reported `No broken requirements found.` There were no dependency changes. The offline CLI demonstration ran in two separate processes, answered the comparison in two rounds, resumed the same thread for the budget question in one round, and reached four messages.

The original tests' endpoint, thread isolation, historical evidence, routing, bounded retries, partial failure, message and citation guarantees remain covered. Two contracts changed intentionally. Provider fixtures now model planning, assessment and synthesis instead of selecting a passage for preassigned goals. A broad AI definition question now has a verified source, so the old expectation of an evidence gap became an assertion for `W-AISYS`. Out-of-corpus behavior still has separate positive tests.

Additional tests cover negative constraints, previously discussed drawbacks, new topics, unfamiliar supported subjects, non-extractive comparison prose, forged or misattributed citations, malformed outputs, unsupported numerical claims, unrequested technology attribution, provider and tool budgets, bounded evidence/history, read-only restoration and recovery that retains multiple supporting passages. Automated tests use a mock HTTP transport with the real Groq SDK and need no credentials.

## Frontend integration contract

```python
from pathlib import Path
from agent.persistence import open_session

with open_session(Path(".runtime/research.sqlite"), groq=True) as session:
    saved = session.snapshot("team")
    result = session.ask("Explain DNS caching.", "team")
```

| Fields | Meaning |
| --- | --- |
| `messages`, `question`, `resolved` | Completed conversation pairs, current input and the resolved request. `snapshot` starts no research, performs no inference and returns an empty dictionary for an unknown thread. |
| `objectives`, `constraints`, `exclusions` | Validated turn scope. Objective IDs belong to their turn. |
| `answer`, `sources`, `evidence` | Displayed answer, catalog metadata for citations actually rendered, and deduplicated retrieved records with their first tool, query and score. |
| `coverage`, `support_quotes`, `gaps`, `reason` | Eligible support by objective, approved live excerpts, objectives with insufficient or partial coverage, and the research stop decision. |
| `events`, `attempted`, `rounds`, `provider_calls` | Ordered events with a node, kind and details; actual local searches, result counts or safe errors; round and provider-call totals. These are observable actions. |
| `mode`, `generation`, `errors` | `groq` denotes accepted model synthesis. `groq-planned` denotes a model plan followed by an evidence-gap response. `degraded-offline` records a provider or validation failure. `offline` is deterministic throughout. `generation` identifies the final renderer independently. |

A snapshot reads the latest graph checkpoint. During an active turn, transient fields may show work in progress. Older Batch 01 checkpoints retain their original fields; consumers should use defaults for new optional fields. The next completed turn populates the new contract.

## Authenticated verification and complete answers

The checks used the configured official Groq endpoint, SDK 1.7.0 and `openai/gpt-oss-120b`. The first two answers below come from the final fresh two-turn recheck on `budget-check-ec4685a8d9-company`. The other three are the separate threads of the five-scenario release run prefixed `release-807a3ae768`. A read-back audit compared every displayed citation with the turn's retrieved IDs and catalog URL, counted the actual HTTP responses, verified four messages after the budget follow-up, and checked the exclusion in the comparison text.

| Case | Groq requests | Tool calls | Rounds | Generation and coverage |
| --- | --- | ---: | ---: | --- |
| IDS/IPS strategy | Plan → Assessment → Assessment → Synthesis | 5 | 2 | Groq synthesis, covered |
| Limited budget | Plan → Assessment → Synthesis | 4 | 3 | Groq synthesis, round limit |
| Exclude deployment | Plan → Assessment → Assessment → Synthesis | 2 | 2 | Groq synthesis, covered |
| DNS resolution and TTL | Plan → Assessment → Assessment → Synthesis | 4 | 2 | Groq synthesis, covered |
| Outside the corpus | Plan | 2 | 2 | Local evidence-gap response, searches exhausted |

All 16 provider requests for these representative turns returned HTTP 200. Four turns accepted Groq synthesis. The astronomy turn used Groq to plan and stopped without synthesis after both indexes failed to supply support. The budget turn retained partial support at the three-round limit. Reusing an unchanged assessment accounts for fewer assessment calls than rounds.

**Quality review.** The first answer explains how passive visibility and inline blocking affect the deployment decision. The second connects software licensing and staffing to the original small-enterprise question, but calling the technology “cost-effective” is stronger than establishing its license cost. The answer acknowledges the missing costed architecture. The model also represented that budget in the resolved question and objectives while returning an empty constraints array. The third answer sticks to the functional comparison and omits deployment. The DNS answer explains who performs the lookup and the TTL freshness/query-volume trade-off. Its suggestion of improved reliability and increased latency is an interpretation that the excerpts do not directly establish. The astronomy response gives no orbital value or citations.

**Failures observed during development.** Posting several cases in quick succession hit the account rate limit. Four captured E2E requests returned HTTP 429. The graph disclosed recovery and completed locally. An early reviewer sometimes miscopied an excerpt or associated it with another objective. The final schema restricts each objective's permitted IDs before generation and the application resolves the exact excerpt. A valid HTTP response also occasionally contained prose with an unsupported citation, including a product recommendation citing only a generic deployment passage. The updated checks reject that result rather than presenting it as Groq synthesis. After the five-case release run flagged the budget answer, recovery was changed to preserve all approved passages for compound objectives and the two-turn case was rechecked.

Repeated diagnosis used more live runs than originally targeted. The local public-output log contains 26 completed development and release turns across the five scenarios, with 72 HTTP 200 and four HTTP 429 responses. This count covers the instrumented E2E runs. One additional isolated synthesis replay was used to diagnose the lexical grounding check. The final verification spaced turns by a minute. The application itself performs no automatic provider retries.

### Representative complete outputs

These are the recorded answers, including their source lists. The display-only correction after capture gives each uncertainty note a separate line and adds punctuation to the gap label; the text below preserves the captured output.

#### 1. IDS/IPS strategy

**Question.** Compare IDS and IPS, explain their advantages, and recommend a deployment strategy for a small enterprise.

```text
Findings
- An IDS monitors activity for signs of an incident and alerts operators, whereas an IPS adds the ability to intervene by acting on suspicious activity. [W-IDPS] [D-PASSIVE]
- A passive IDS provides visibility by inspecting a copy of traffic without affecting the forwarding path, while an inline IPS can drop suspect traffic before it reaches a host, though mistaken blocks may interrupt legitimate traffic. [D-PASSIVE] [D-INLINE]

Recommendations derived from the evidence
- Start with an IDS/IPS pilot that monitors potential prevention actions to tune rules, then, after identifying critical assets and assessing staffing or external partner capacity per NIST guidance, move to inline blocking for the small enterprise. [D-PILOT] [D-SMB]

Uncertainty
Coverage is limited to the bundled source collection.

Sources
- [W-IDPS] NIST, Guide to Intrusion Detection and Prevention Systems (IDPS) (2007 edition, overview and sections 2.1-2.2). https://csrc.nist.gov/pubs/sp/800/94/final
- [D-PASSIVE] NIST, Guide to Intrusion Detection and Prevention Systems (IDPS) (Sections 4.2.2 and 4.3.4, network sensors). https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-94.pdf
- [D-INLINE] NIST, Guide to Intrusion Detection and Prevention Systems (IDPS) (Sections 4.2.2 and 4.3.4, network sensors). https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-94.pdf
- [D-PILOT] NIST, Guide to Intrusion Detection and Prevention Systems (IDPS) (Sections 4.3.4 and 4.4.1, prevention and implementation). https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-94.pdf
- [D-SMB] NIST, NIST Cybersecurity Framework 2.0: Small Business Quick-Start Guide (Govern and Identify, PDF pages 3-4). https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.1300.pdf
```

#### 2. Limited budget

**Question.** What if the company has a limited budget?

```text
Findings
- Suricata provides both network intrusion detection and inline prevention capabilities, and because it is open‑source software released under the GPL, it can be used at no licensing cost, making it a cost‑effective core technology for small enterprises. [W-SURI]

Recommendations derived from the evidence
- Begin with an IDS/IPS pilot that monitors would‑be prevention actions to tune rules before enabling inline blocking, place sensors strategically to cover critical traffic, and follow NIST guidance for small businesses by first identifying essential assets, documenting risks, and deciding whether internal staff or an external partner will manage the solution. [D-PILOT] [W-IDPS] [D-SMB]

Uncertainty
Insufficient evidence to fully address the following objectives.
- recommend a deployment architecture that balances detection and prevention while staying within a limited budget The collection supplies no site-specific staffing costs, hardware quotes or savings estimates. Coverage is limited to the bundled source collection. The research round limit was reached.

Sources
- [W-SURI] Open Information Security Foundation, What is Suricata (Project overview and license, sections 1 and 1.1.1). https://docs.suricata.io/en/latest/what-is-suricata.html
- [D-PILOT] NIST, Guide to Intrusion Detection and Prevention Systems (IDPS) (Sections 4.3.4 and 4.4.1, prevention and implementation). https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-94.pdf
- [W-IDPS] NIST, Guide to Intrusion Detection and Prevention Systems (IDPS) (2007 edition, overview and sections 2.1-2.2). https://csrc.nist.gov/pubs/sp/800/94/final
- [D-SMB] NIST, NIST Cybersecurity Framework 2.0: Small Business Quick-Start Guide (Govern and Identify, PDF pages 3-4). https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.1300.pdf
```

#### 3. Exclude deployment

**Question.** Compare IDS and IPS, but do not discuss deployment.

```text
Findings
- An IDS monitors activity for signs of an incident and alerts operators, whereas an IPS adds the ability to intervene when it detects suspicious activity. [W-IDPS]

Uncertainty
Coverage is limited to the bundled source collection.

Sources
- [W-IDPS] NIST, Guide to Intrusion Detection and Prevention Systems (IDPS) (2007 edition, overview and sections 2.1-2.2). https://csrc.nist.gov/pubs/sp/800/94/final
```

#### 4. DNS resolution and TTL

**Question.** How do recursive DNS resolution and TTL caching work together, and what changes when the TTL is short?

```text
Findings
- A recursive resolver obtains the full answer on behalf of the client and stores the result in its cache, reusing that record for the duration of its TTL; the TTL value (in seconds) defines the maximum time the cached entry may be reused, and a zero TTL forces the resolver to use the record only for the current transaction. [D-RECURSE] [D-TTL]
- Caching reduces the number of repeated queries to authoritative servers, but when the TTL is short the cached entry expires quickly, causing the resolver to perform more frequent lookups and thus increasing query traffic. [D-CACHE]

Interpretation
- With short TTLs the benefit of caching diminishes because records are refreshed often, which can degrade performance due to higher lookup latency and load on upstream servers, while also improving freshness and reliability after changes. [D-TTL] [D-CACHE]

Uncertainty
Coverage is limited to the bundled source collection.

Sources
- [D-RECURSE] RFC Editor, Domain Names – Concepts and Facilities (RFC 1034 (1987), section 4.3.1). https://www.rfc-editor.org/rfc/rfc1034
- [D-TTL] RFC Editor, Domain Names – Concepts and Facilities (RFC 1034 (1987), section 3.6). https://www.rfc-editor.org/rfc/rfc1034
- [D-CACHE] RFC Editor, Domain Names – Concepts and Facilities (RFC 1034 (1987), sections 2.2 and 3.6). https://www.rfc-editor.org/rfc/rfc1034
```

#### 5. Outside the corpus

**Question.** What is the orbital period of Kepler-452b?

```text
Uncertainty
Insufficient evidence to answer this question using the bundled sources.
```

## Remaining work

The core and read-only restoration interface are implemented and tested. The frontend, final assessment write-up, recording and authorized GitHub publication remain pending. Further quality work would need an independently labeled set of claim/evidence pairs, particularly for negative constraints, overstated operational inferences, ambiguous follow-ups and cost claims. This batch does not establish a general factuality score.
