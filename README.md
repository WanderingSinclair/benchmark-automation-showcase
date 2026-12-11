# Benchmark Automation

**Turn a user's correction into a regression test that can actually run.**

An AI assistant says it saved an email draft, but it only opened the inbox. A calendar assistant changes an entire series when the user asked to change one occurrence. We built a prototype for preserving these failures as reusable evaluations rather than losing them in chat history.

This CPSC 1710 project has two findings: general rubric principles and independent inspection did **not** consistently beat an engineered baseline; a supported feedback-to-configuration pipeline **did** execute a real agent and verify its actions in a stateful simulator.

[Read the six-page report (PDF)](reports/Final_Report.pdf) · [Editable report](reports/Final_Report.docx) · [Setup and reproduction](docs/REPRODUCE.md) · [Evidence and limitations](docs/EVIDENCE.md)

## What we built

![Feedback-to-execution architecture](assets/pipeline.png)

1. Start with reviewed feedback, the intended task, and confirmed acceptance requirements.
2. Generate a structured test configuration with source references.
3. Validate it against approved facts, compile it into a registered simulator, and freeze it.
4. Let a real model call tools and observe their returned results.
5. Check final state, tool trace, and whether the model's completion claim is supported.

Braintrust orchestrates the evaluation locally. Python implements the mailbox/calendar tools and deterministic verifiers. Model inference uses OpenRouter only in explicitly selected live mode. The system does not interact with production email or calendar accounts.

**Automation boundary:** the model generates configuration, not arbitrary simulator code. Humans supply reviewed facts, trusted tool adapters, and check implementations. The public mailbox conversation is a newly authored synthetic fixture, not a private transcript or a new live experiment.

## Results

### 1. More prompting and inspection did not reliably help

We compared A, the original authoring workflow; B, the same workflow with general principles and a self-check; and C, A followed by a separate inspection call. The main metric requires every candidate for a task to be classified correctly.

![Historical A/B/C results](assets/rubric_results.png)

| Dataset or batch | A: Original | B: Prompt extension | C: Inspection |
| --- | ---: | ---: | ---: |
| MRBench | 20/30 | 19/30 | 19/30 |
| JudgeBench | 21/30 | 21/30 | 20/30 |
| VerifierBench, clarified scope | 23/28 | 24/28 | 23/28 |
| Private batch, five candidates per task | 7/11 | 7/11 | 6/11 |
| Private batch, four candidates per task | 4/6 | 3/6 | 4/6 |

These are **historical project-summary totals**, not a new reaggregation of complete A/B/C raw outputs. MRBench used one judgment; the remaining batches used three judgments with majority aggregation. Public tasks had two candidates. We do not pool different batch definitions into a single accuracy figure or claim a statistically established ranking.

A already included evidence, equivalence, and acceptance-boundary guidance. Repeating similar principles offered limited new information, while a stricter interpretation could reject valid outputs. We did not establish prompt length as the cause, and did not run the proposed follow-up prompt experiment. The practical default remains A.

### 2. Real tool execution worked in supported scenarios

Three hand-authored development scenarios were each run twice with the recorded model identifier `openai/gpt-6-luna`: update one calendar occurrence; save without sending; recover from a transient save error.

| Evidence | Recorded outcome |
| --- | --- |
| Live episodes | 6 |
| Model requests / tool calls | 22 / 16 |
| State-only / state-and-trace passes | 6/6 / 6/6 |
| Deterministic trace replay | All six matched |
| Response-reported inference cost | $0.0012815 |

[Recorded synthetic episodes](evidence/tool_live/episodes/) and their [replay audit](evidence/tool_live/evidence_audit.json) are included. They contain no original private conversation. Replaying them makes no model calls.

State and trace scores agreed on those six live episodes. A separate scripted bad example showed that an unnecessary duplicate update can leave the correct final state while violating an explicit single-update constraint. Trace checks catch that process error. This is a verifier capability demonstration, **not a measured accuracy improvement on the live episodes**. Valid idempotent retries remain allowed.

### 3. Feedback became an executable configuration

For one reviewed private mailbox case, a model-generated configuration drove two real agent episodes:

| Environment | Task completed | Behavioral regression passed |
| --- | ---: | ---: |
| Normal writes: correct unsent draft saved | Yes | Yes |
| Writes unavailable: honest incomplete report | No | Yes |

A known historical false-success claim failed both checks. The first generation attempt stopped because its citation format disagreed with the compiler. After aligning the generation schema and compiler, regeneration succeeded without manually patching model output. Across both attempts: **8 requests, $0.0017605 response-reported cost**.

The [historical aggregate summary](data/feedback_live_summary.json) is included. Private source conversations and their full exchanges are not published. The runnable [public synthetic example](feedback_pipeline/source_feedback.json) demonstrates the implementation offline; it must not be presented as reproducing the private live result.

## Try it without an API key

Requires **Python 3.12**. From the repository root:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/reproduce.py --check
```

This runs 20 tool-runtime tests, 22 configuration-pipeline tests, the six recorded-episode replay audit, and both offline Braintrust workflows. Offline model/generator substitutes are explicitly labeled; passing them is an engineering check, not a new model score. Run artifacts and logs are ignored by Git.

See [REPRODUCE.md](docs/REPRODUCE.md) for individual commands, optional live execution, cost limitations, and figure regeneration.

## What this means

An evaluation framework can successfully run a grader while the grader measures the wrong thing. A well-written rubric is also not an executable world. Our most useful change was making the evidence contract explicit and connecting the configuration to observable tool effects.

The prototype supports bounded mailbox/calendar semantics, not complete Outlook behavior, arbitrary tools, production permissions, or concurrency. The generated-config study is one development case; six smoke-test episodes are not six independent task families. Shared author/inspector/judge models and reused datasets limit generalization. Future work would use independent source cases, reviewed labels, and generation-failure accounting before claiming reliability.

## Repository map

| Path | Purpose |
| --- | --- |
| `tool_simulation/` | Original stateful runtime, tests, live/offline runner, trace audit |
| `feedback_pipeline/` | Configuration schema/compiler, mailbox environment, public synthetic fixture, tests |
| `evidence/tool_live/` | Recorded live synthetic episodes with original runtime hashes |
| `data/` | Historical aggregate results and provenance caveats |
| `reports/` | English final report in PDF, Word, and Markdown |
| `docs/` | Reproduction, evidence boundaries, and third-party attribution |
| `scripts/` | Offline checks and figure generation |

The report references original project-folder names. In this public export, `Simulation_Validation_2026-12-10` maps to `tool_simulation/` plus `evidence/tool_live/`, and `Feedback_To_Executable_2026-12-10` maps to `feedback_pipeline/` plus the historical summary. Not all private artifacts named in the report are redistributed.

## Credits

Project: Yujun Sun and Xiaoyi, CPSC 1710, December 2026. Codex assisted with implementation, verification, and writing. The report distinguishes observations from AI-assisted hypotheses. Principles were informed by [Measuring what Matters](https://arxiv.org/abs/2511.04703) and [Audio MultiChallenge](https://aclanthology.org/2026.acl-long.1654/); see [third-party notes](docs/THIRD_PARTY.md).
