# Batch 03 delivery checkpoint

Verified on Windows with CPython 3.13.17, starting from `1a7454c`. The Windows launcher is in commit `31baee0`. The [README](../README.md) contains the reviewer quick start, examples and four selected screenshots.

| Check | Observed result |
| --- | --- |
| Automated tests | `.\.venv\Scripts\python.exe -m pytest -q` passed all 70 tests, including missing-environment and missing-dependency launches from another directory. |
| Dependency set | `.\.venv\Scripts\python.exe -m pip check` reported no broken requirements. Installed versions matched all 72 pins. The launcher uses the Python standard library and the existing Streamlit installation. |
| Windows launcher | Started the actual batch file twice through Windows `cmd.exe` from a different directory. An isolated Edge session received the browser-open URL and confirmed a healthy server at that address before submitting a question. The servers bound to ports 8502 and 8503. An independent listener on the first port survived the second launch. |
| Shutdown and persistence | Sent a console Ctrl+C and answered Windows' batch termination prompt. Both listeners closed. On restart, the bookmark restored the test conversation. Its budget follow-up retained IDS/IPS context and cited `W-SURI` and `D-SMB`. The database contained four messages. Windows returned 255 for the confirmed batch termination. The conventional Streamlit command returned 0 on shutdown. |
| Offline CLI | With an isolated database, the full IDS/IPS question reached the covered decision in two rounds. A second process completed the follow-up in one round. The astronomy query exhausted available searches in two rounds and returned an evidence gap with zero citations. |
| Documentation and privacy | Verified the README's relative links and the four selected PNGs against the original 19-capture review set. The selected assets show public demonstration topics and contain only image and color data. Repository and reachable-history checks found no matching credentials, runtime databases or private conversation files. Git commit metadata includes the configured author's email. |
| Groq | The preceding authenticated browser check accepted planning, assessment and synthesis for a public firewall question. Batch 03 used offline checks and consumed no additional Groq quota. [Authenticated browser record](batch-02.5.md) |

The launcher opens the browser using the readiness message from pinned Streamlit 1.68.0. Repeat the occupied-port and browser-open checks after a Streamlit upgrade. Browser automation used isolated headless Edge. The macOS and Linux commands are documented and await native verification.

## Submission handoff

1. When the approved files arrive, place the report at `docs/technical-report.pdf` and the diagram at `docs/assets/architecture.png`, or use the delivered diagram's actual extension. Link both files from the README. Check that the report is one to two pages, renders legibly, and includes the supplied diagram. Review the files and metadata for public release, stage only those files and the README, then commit locally.
2. Supply the recorded multi-step, multi-turn demonstration required by the assessment.
3. Once publication is authorized, sign in to the intended GitHub account and create an empty **public** repository named **researchflow-ai**. Leave repository initialization options unchecked. Add its HTTPS URL as `origin`, run `git push -u origin main`, and complete Git Credential Manager's sign-in prompt if requested. Verify the README, screenshots and report from a signed-out browser. The local publication review found no remote, no GitHub CLI and no cached GitHub account in Git Credential Manager. [GitHub existing-project guide](https://docs.github.com/en/migrations/importing-source-code/using-the-command-line-to-import-source-code/adding-locally-hosted-code-to-github) · [GitHub credential guidance](https://docs.github.com/en/get-started/git-basics/caching-your-github-credentials-in-git)
