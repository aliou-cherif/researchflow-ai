# Batch 02.5 application checkpoint

3 December 2026. Local `main` advanced from `fe55556` to application commit `3001b7a`. The following documentation commit records the verification. The graph, CLI, corpus, provider configuration and application dependency lock retain their Batch 02 implementations.

## Using the workspace

```powershell
.\.venv\Scripts\python.exe -m streamlit run streamlit_app.py
```

Open the loopback address printed by Streamlit. **New research** opens a draft. Ask a question, inspect an inline citation or a cited passage, then expand **Research activity** to see the path that produced the answer. Select a recent title to switch threads. **Conversation details** contains the rename form, stable thread ID and manual resume control. Existing bookmarks and CLI-created threads use the same SQLite database.

## Design and persistence

- The opening screen keeps the graphite surfaces, teal accent and editorial heading. A ruled list aligns topics with actionable questions. Browser inspection led to left-aligned desktop columns and a stacked layout on narrow screens. All four examples run the local research workflow.
- The sidebar shows the current title and up to six recent saved conversations. The initial question supplies a short deterministic title. A user can save a title of up to 80 characters, including before the first submission. Drafts without a saved exchange stay outside the recent list.
- `ui/library.py` stores the original and custom titles in one SQLite table keyed by the existing thread ID. It reads root checkpoint keys for recency and uses `Session.snapshot` to derive missing original titles. Lazy backfilling preserves an existing manual name. This supports older data and CLI-created research without a migration or additional provider call.
- The preceding exchange appears inline above a follow-up. Older messages are available in pages of eight. A historical answer carries its own saved bibliography. Only the matching latest completed turn receives detailed activity and source cards.
- Research activity groups events at each recorded node start. A return from Evaluator to Researcher appears as a second visit with its round number. Open a stage for queries, outcomes, passage IDs or the routing reason. The source panel counts passages and distinct catalog publication IDs separately. Latest-turn inline citations open the original publisher URLs.
- Submission callbacks queue a question for one thread. The page consumes it before executing the graph. A successful turn refreshes the workspace from SQLite. Opening the app, switching threads, editing a title and refreshing a page read existing research.

## Verification

| Scenario | Observed result |
| --- | --- |
| Automated regression | `.\.venv\Scripts\python.exe -m pytest -q` returned **68 passed in 15.14 seconds**. The 60 baseline cases remain, with eight additional cases for titles, navigation, restoration, invalid names, chronology and previous-turn visibility. Existing UI assertions now address the named resume field, passage counts and the deliberately changed history layout. |
| Offline browser and CLI | The small-enterprise IDS/IPS query executed both tools, four retrieval calls in two rounds and cited five passages from two publications. Two incomplete objectives triggered a retry. The budget follow-up retained the subject and cited `W-SURI` and `D-SMB`. The separate offline CLI run also reached the covered decision in two rounds. |
| Saved conversations | Browser checks covered automatic naming, keyboard focus on Save title, manual renaming, switching, a fresh conversation and page reload. Stopping and restarting the server on the same port and database restored the same checkpoint ID, custom title and four messages. |
| Authenticated browser | One public submission, “What is a firewall?”, produced `groq` synthesis using `openai/gpt-oss-120b`. One round, one retrieval, three provider requests, an accepted plan, assessment and synthesis, citation `W-FW`, and zero recoverable errors. The finding described policy-based filtering between hosts or networks. |
| Recovery and evidence gaps | With a missing-credential fixture confined to the restarted review process, the firewall query showed **Offline fallback**, zero provider requests, one successful retrieval and the NIST citation. An unsupported astronomy question showed insufficient evidence and zero cited passages. Automated tests also cover locks, rejected provider output, timeouts, rate limits and input validation. |
| Responsive browser | Isolated headless Microsoft Edge rendered 1280 × 820 and 390 × 844 CSS-pixel viewports. Inspected the empty workspace, busy state, answer, follow-up, navigation, rename form, source details, evidence gap, fallback, workflow and expanded tool results. Narrow checks exercised the open and closed sidebar, a 75-character title, a 1,010-character question, and wrapped source URLs. The composer stayed in the viewport. |
| Dependencies and privacy | `.\.venv\Scripts\python.exe -m pip check` reported no broken requirements. All 72 installed distributions listed in the lock matched their pins. Playwright was installed only in an ignored review directory. A counts-only scan compared project files and reachable Git blobs with the configured credential and common secret patterns. It found no matches or tracked runtime artifacts. Ignore checks covered `.env`, SQLite and screenshots. |

The browser review used temporary databases and constrained browser page requests to localhost. Groq received the single public authenticated question through the existing backend. An initial native Edge launch presented a profile prompt. The verification used isolated headless sessions, and the temporary native review profile was removed.

## Review evidence

Nineteen local PNG captures are in `.runtime/batch025-review/screenshots/`. The desktop series includes `desktop-empty.png`, `desktop-answer.png`, `desktop-followup.png`, `desktop-navigation.png`, `desktop-rename.png`, `desktop-sources.png`, `desktop-workflow.png`, `desktop-tools.png`, `desktop-gap.png`, `desktop-busy.png`, `desktop-live.png` and `desktop-missing.png`. The narrow series covers the empty state, conversation, sidebar, workflow, source, long title and long input. The busy and authenticated captures were taken during the one live check, before the final copy edit to suggested questions.

## Limits and handoff

Recent navigation inspects the latest twelve checkpointed threads to fill six slots. Older threads remain available by bookmark or ID. Names are descriptive labels, so two conversations can share a title. Renaming either one disambiguates them. Detailed historical traces remain outside the workspace’s latest-snapshot interface. Offline retrieval remains limited to the 29 bundled records and passages.

Visual verification covered Edge at the two stated viewport sizes. Physical mobile browsers, screen-reader sessions and other browser engines remain untested. The remaining recruitment deliverables are the short technical write-up with architecture diagram, the recorded demonstration, and authorized GitHub publication.
