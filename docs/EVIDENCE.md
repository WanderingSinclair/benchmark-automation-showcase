# Evidence and publication boundaries

| Claim | Public evidence | Limit |
| --- | --- | --- |
| B/C did not consistently improve A | `data/rubric_results.json`, report | Historical summary; missing complete A/B/C draft/vote archive prevents independent reaggregation |
| Real agents used stateful tools | Six raw synthetic episodes in `evidence/tool_live/` | Three development scenarios, two seeds each |
| Tool records are reproducible | Original manifest hashes, raw tool exchanges, audit script | Exact replay within our simulator, not certification against real Outlook/Calendar |
| State-only can miss a process error | Offline duplicate-update control and runtime tests | Explicit single-update contract; valid retries are different |
| Reviewed feedback drove real execution | Historical aggregate in `data/feedback_live_summary.json` | One private development case; raw private source not redistributed |
| Public implementation runs end to end | Public synthetic fixture plus offline protocol clients | No new live generation result on that synthetic source |

The published tool runtime's four manifest-hashed files are unchanged from the recorded live run. The feedback runner has a portability change: credentials are taken from `OPENROUTER_API_KEY`, not an author's absolute filesystem path. Its input is a newly authored synthetic conversation with an explicit provenance file. Neither modification is disguised as part of the historical live experiment.

Original private conversation archives, private candidate sets, account usage responses, local `.env` files, authentication headers, and machine-specific logs are excluded. The report records the stopped first generation attempt and the schema/compiler repair; it does not imply first-attempt success or untouched holdout validation.

The six-page report includes Showcase and Debrief. This repository's README is the self-contained external-facing Showcase for Component 2. Presentation material is a separate Component 1 submission and is not silently selected from multiple slide versions here.
