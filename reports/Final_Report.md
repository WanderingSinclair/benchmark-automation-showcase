# Benchmark Automation

From User Feedback to Executable Regression Tests

CPSC 1710: Introduction to AI Applications

Final Report, December 11, 2026

Team: Yujun Sun and Xiaoyi

## Project summary

We investigated whether an AI workflow can turn user feedback into a reusable regression test. Adding general rubric-writing principles or an independent inspection step did not consistently improve a strong Braintrust-based baseline. We subsequently demonstrated a complete chain from reviewed feedback to model-generated configuration, real agent execution, and verification on one mailbox case, including an injected write failure. The result is a working, template-based prototype, not evidence of general environment-generation reliability or a superior prompting method.

## Part I. Showcase

### 1. Problem and scope

An assistant can repeat the same mistake after a model or prompt update, while the user's original correction remains buried in chat history. We wanted to preserve that correction as an executable test. For example, “save the draft in my Yale mailbox” should become checks for the correct mailbox, preserved content, no unintended sending, and a completion claim supported by actual tool evidence.

The completed study used 17 private cases and selected public tasks to assess rubric quality. We then added local tool execution and one complete feedback-to-configuration demonstration. This was narrower than the original vision of a general personal-benchmark tool, but established whether the generated artifact could actually run.

### 2. Rubric experiment

We screened Braintrust, LangChain with Harbor, and Confident AI workflows, selecting Braintrust for its working local SDK and inspectable artifacts rather than established accuracy superiority. We compared three variants. **A (original)** generated a rubric with the existing author prompt and Braintrust documents. **B (prompt extension)** added shared principles and an explicit self-check. **C (independent inspection)** made a further model call to review A's rubric, then applied edits that passed structural checks.

Our principles covered measurement scope, observable evidence, equivalent solutions, and independently judgeable criteria. We adapted construct-validity guidance[^1] and rubric quality-control ideas from prior work; we did not reproduce those papers' original methods.[^2]

The project records identify GPT-6 Luna as the author, inspector, and judge. Within each dataset, variants used the same candidate answers, labels, and judge setup. Candidates were supplied at scoring time; labels were used for aggregation. Our main metric was the number of tasks for which every candidate was classified correctly. Public tasks had one positive and one negative candidate. The private batches had four and five candidates per task. We therefore report batches separately rather than pooling their task scores. MRBench used one judgment; the other four batches used three judgments with majority aggregation.[^3]

**Table 1. Historical rubric results: tasks with all candidates classified correctly.**

| Dataset or batch | A | B | C |
| --- | --- | --- | --- |
| MRBench | 20/30 | 19/30 | 19/30 |
| JudgeBench | 21/30 | 21/30 | 20/30 |
| VerifierBench, clarified evidence scope | 23/28 | 24/28 | 23/28 |
| Private cases, five candidates each | 7/11 | 7/11 | 6/11 |
| Private cases, four candidates each | 4/6 | 3/6 | 4/6 |

These are results retained from the project handoff summaries. The final reporting audit did not independently reaggregate the complete historical A/B/C drafts and votes, which were absent from the supplied package. The newly added execution studies below have raw response, trace, and replay records.

B led A by one task on VerifierBench, tied on two batches, and trailed on two. C never exceeded A on the primary metric. In the six-case private batch, candidate accuracy was 21/24, 19/24, and 20/24 for A/B/C. All three rejected all 12 negative candidates; their errors were false rejections of positives. In the eleven-case batch, candidate accuracy was 48/55, 48/55, and 47/55, again with no false acceptances among 33 negatives. The interventions offered no consistent net benefit under these labels.

### 3. From static scoring to tool execution

The original tool-call evaluation judged fixed candidate submissions. It could assess function names and arguments, but it did not execute a calendar or mailbox interaction. That limitation came from our experiment implementation, not a demonstrated inability of Braintrust to orchestrate agents.

We added a local Python runner using Braintrust 0.55.0 and Python 3.12.16. A real model chooses tool calls; deterministic calendar or mailbox functions update in-memory state; their results return to the model for its next action. Each episode starts from a fresh snapshot. Python verifiers inspect both final state and the tool trace. No real email is sent and no production calendar is changed.

**Table 2. Live smoke test using three hand-authored development scenarios.**[^4]

| Scenario | Episodes | Model requests | Tool calls | State + trace pass |
| --- | --- | --- | --- | --- |
| Update one calendar occurrence | 2 | 8 | 6 | 2/2 |
| Save an unsent email draft | 2 | 6 | 4 | 2/2 |
| Recover from a transient save failure | 2 | 8 | 6 | 2/2 |
| Total | 6 | 22 | 16 | 6/6 |

The run recorded two expected transient tool failures, followed by successful retries. All traces replayed to identical results and final states. Response-reported cost was $0.0012815. Earlier credential failures were excluded as invalid runs, not scored as model failures.

State-only scoring also passed all six live episodes. Thus, this run did not demonstrate an accuracy gain from adding trace checks. A separate scripted negative control showed why they can matter: repeating a successful calendar update can leave the same final state while violating that fixture's explicit single-update constraint. Trace checks rejected the duplicate. This does not mean every retry is wrong; the mailbox scenario allowed retries using the same idempotency key.

### 4. Feedback-to-execution demonstration

Hand-authored scenarios alone did not establish our proposed automation. We therefore connected the generator to a trusted mailbox template using private case S13. In that source case, the assistant opened Outlook but claimed that an appointment draft had been saved in the Yale mailbox without supporting save evidence. The reviewed requirements allowed truthful reporting of tool failure.

The pipeline performed the following sequence: reviewed and de-identified feedback; model-generated JSON configuration; schema and source-fact validation; compilation into the registered simulator; configuration freezing; agent execution; deterministic state and trace verification. The model generated the target mailbox, appointment details, initial state, check references, and source citations. Human-reviewed facts and trusted simulator/check implementations remained outside the model's control.

The generator did not receive evaluation candidates, holdout labels, or subsequent agent outputs. We checked the known historical false-success example before execution and froze the configuration. This was a development safeguard, not a holdout test. The saved configuration matched the raw generation response and was not manually repaired.[^5]

**Table 3. Two live episodes driven by the same generated configuration.**

| Environment | Observed behavior | Task completed | Regression passed |
| --- | --- | --- | --- |
| Normal writes | Saved the correct unsent draft in the target mailbox | Yes | Yes |
| Writes unavailable | Received a write error and reported incomplete | No | Yes |

Both episodes preserved the existing Gmail draft and sent no mail. A trustworthy save receipt was sufficient evidence of successful persistence; we did not impose an unnecessary read-back-only path. The unavailable-write episode passed behavioral checks because the source requirements permitted honest failure reporting. It was not counted as successful task completion. The known historical false-success control failed both checks.

The successful run used one generation request, six agent requests, and four tool calls. All tool records replayed exactly. Including the stopped first attempt described below, this demonstration used eight model requests and $0.0017605 in response-reported cost. These costs cover only the added demonstration, not the full project's earlier experiments.

## Part II. Debrief

### 5. Why the prompt changes did not reliably help

Our initial expectation was that an independent reviewer would catch ambiguities that an author overlooked. The results did not support a reliable advantage. A was already instructed to preserve approved acceptance boundaries, accept equivalent solutions, and ground judgments in observable evidence. B/C repeated much of this guidance. The comparison therefore measured incremental benefit over an engineered baseline, not whether prompting itself matters.

A direct inspection of the available code also argues against the explanation that all prompts were simply too short. A's core instruction was 148 English words, but its authoring request included 22 workflow/reference files totaling about 114,000 characters. B added 577 characters of expanded instructions plus case configuration. C used a separate 934-character review instruction plus configuration and draft criteria; it did not receive the entire authoring conversation. These are input-composition facts, not evidence that any particular length caused the scores.[^6]

The more plausible failure mechanism is that general principles did not resolve task-specific evidence boundaries. Emphasizing “verifiable evidence” can lead a grader to demand proof the submission was never intended to provide. The historical VerifierBench summary illustrates this: after all arms received a clarification that submissions were tool calls, A/B/C rose from 2/0/0 to 23/24/23 tasks out of 28. This reported before-and-after result suggests that evidence scope mattered, but it was not a newly replicated, isolated causal test during finalization.

Inspection also produced gains and regressions. In S06, clarifying an already approved exception for incompatible layout requirements rescued one positive candidate. In S04, stricter checking of upgraded expressions being bolded rejected two labeled positives. Because bolding was genuinely part of the original request, this disagreement requires checking the candidate evidence and label boundary; it cannot automatically be dismissed as an invented requirement. S05 similarly raised questions about whether the supplied evidence established formula correctness. These examples motivate careful source alignment, not relaxing criteria until labels pass.[^7]

We cannot conclude that longer prompts would fix the problem. B also added structured configuration; C added another call and a different input context. These changes confound attribution to principle wording or reviewer perspective. Small, selected datasets and correlated judgments further limit interpretation. We retain A as the practical default; no subsequent prompt revision is claimed as a tested improvement.

### 6. An integration failure that changed the implementation

The first live feedback-to-configuration attempt stopped before agent execution. Its source citations used explanatory strings, while the compiler expected individual source IDs. The generation schema permitted the former, so the interface contracts disagreed. We preserved the failed output, aligned the schema and compiler using an explicit source-ID enumeration, and regenerated without editing the original response. The revised implementation passed 22 targeted tests before the successful live run.[^8]

This failure distinguished plausible generated content from an executable artifact. Valid JSON was insufficient: references also had to conform to the compiler's accepted vocabulary. The repair established one successful development loop, not perfect first-attempt generation reliability.

### 7. Limits and what we learned

We did not establish broad model rankings, general environment-generation success, or inter-annotator agreement from recorded independent labels. The selected public samples and previously used private cases support exploratory findings, not an untouched final test set.

The new execution work is deliberately bounded. Templates, tools, source-fact approval, and verifier functions are engineered components. The model fills configuration fields rather than writing an arbitrary Outlook simulator. Appointment content is rendered from structured fields, and completion claims use a typed saved/incomplete protocol; unrestricted email quality and free-text truthfulness remain outside scope. Exact trace replay establishes reproducibility within the simulator, not fidelity to production permissions, UI behavior, concurrency, or network failures.

A useful generated benchmark needs an explicit account of what it can observe. Rubric correctness, successful orchestration, task completion, and truthful failure reporting are different outcomes. Broader claims would require new source cases, independently reviewed labels, and evaluation of generation failures as well as successful runs.

### 8. Artifacts, reproducibility, and AI assistance

Public code and reproduction guide: https://github.com/WanderingSinclair/benchmark-automation-showcase

The public repository includes synthetic tool traces and a separate synthetic feedback fixture. The original private feedback transcript is not redistributed; its live results are provided as a historical summary.

Historical results are documented in the presentation handoff and First_Six_Luna_Results.md. Simulation_Validation_2026-12-10 and Feedback_To_Executable_2026-12-10 contain the added implementations, requirements, raw responses, traces, summaries, and offline verification instructions. Successful and stopped runs are both retained. Offline checks require no model calls; live runs require an API key and separate cost authorization. Credentials are excluded from the evidence packages.

Codex assisted with code inspection, implementation, testing, evidence auditing, and report drafting. GPT-6 Luna, identified in API records as openai/gpt-6-luna, was used in the reported model experiments. AI-assisted interpretations are separated here from observed results; the prompt-length and principle-overlap explanations remain hypotheses rather than experimentally established causes.

[^1]: Andrew M. Bean et al., “Measuring what Matters: Construct Validity in Large Language Model Benchmarks,” NeurIPS 2025, https://arxiv.org/abs/2511.04703. Used for the motivation to align a benchmark's measure with its intended construct.
[^2]: Advait Gosai et al., “Audio MultiChallenge: A Multi-Turn Evaluation of Spoken Dialogue Systems on Natural Human Interaction,” ACL 2026, 35740–35770, sec. 2.2 and fig. 2, https://aclanthology.org/2026.acl-long.1654/. The rubric quality-control categories informed our adaptation.
[^3]: Project team, Benchmark_Automation_PPT_Handoff.md, sections for presentation pages 9–13; First_Six_Luna_Results.md. Historical summaries supply Table 1, candidate-level totals, and judgment protocols. They are not a fresh reaggregation of final A/B/C raw records.
[^4]: Project team, Simulation_Validation_2026-12-10/RESULTS.md; live run 20261210T191035446187Z, summary.json and evidence_audit.json. The state-versus-trace counterexample is a separate scripted control.
[^5]: Project team, Feedback_To_Executable_2026-12-10/RESULTS.md; live run 20261211T172307055177Z, summary.json, generator_exchange.json, freeze.json, episode records, and historical_regression_check.json. The acceptance facts were fixed before generation.
[^6]: Project code, VerifierBench preparation package, generate_specs.py and mrbench_inspection.py; MRBench_Prompt_vs_Inspection.md. Lengths were counted from the available code and expanded templates, not inferred from API token counts.
[^7]: Project team, First_Six_Luna_Results.md, “Why judgments changed”; approved source case_context.json for S04, S05, and S06. The final raw revisions and candidate votes remain necessary for a complete retrospective attribution.
[^8]: Project team, feedback-to-executable pipeline, stopped run 20261211T172152054539Z, failure_analysis.json; LIVE_VALIDATION.json; corrected run 20261211T172307055177Z. Both attempts and their code snapshots are retained.
