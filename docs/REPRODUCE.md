# Reproduction guide

## Offline first

Use Python 3.12 and install the pinned packages in the root `requirements.txt`. No Braintrust account or API key is required for the commands below. Both SDK runners pass `--no-send-logs`.

```bash
python scripts/reproduce.py --check
```

The script runs these checks in separate processes:

```bash
python -m unittest discover -s tool_simulation -p 'test_*.py' -v
python -m unittest discover -s feedback_pipeline -p 'test_*.py' -v
python tool_simulation/audit_live_tool_run.py evidence/tool_live
python tool_simulation/run_tool_simulation.py offline
python feedback_pipeline/run_feedback_pipeline.py offline
```

Expected: 20 and 22 unit tests pass; all six saved live tool traces replay; the public feedback fixture passes compilation and executes its normal and unavailable-write protocol scenarios. The offline tool set includes intentionally bad controls, so not every episode should pass its behavioral score. The saved live run has 6/6 state-and-trace passes. See each runner's summary rather than treating every SDK completion value as accuracy.

Logs appear in `verification_logs/`; new offline artifacts appear under each runner's ignored run directory. No private source files or machine-specific directories are needed. `simulation_probe.py` supplies the original World implementation; its legacy standalone main expects upstream private workspace files and is not a supported reproduction entry point. Use the commands above.

## What can and cannot be reproduced

- **Exact replay:** the six published synthetic live traces, tool results, state hashes, and runtime code hashes.
- **Offline implementation:** all 42 unit tests and the public synthetic feedback-to-configuration workflow.
- **Historical aggregation only:** the A/B/C table and private feedback live summary. Their full raw private inputs are not included; the public fixture is not a byte-identical reconstruction.
- **No claim of deterministic new inference:** even the same model label or seed need not produce the same response later. An immutable provider model revision was not supplied in the historical responses.

## Optional live execution

Live mode makes paid OpenRouter requests. This publication did not run any new live experiment. The code retains the historical `openai/gpt-6-luna` identifier; check availability, provider compatibility, and current prices before using it. The scripts' price assumptions are historical estimates, not a billing guarantee. Prefer a temporary provider key with a hard account-side limit.

Set the key only in your local terminal, without placing it in source or command history:

```bash
read -s OPENROUTER_API_KEY
export OPENROUTER_API_KEY
```

Review a plan before opting in:

```bash
python tool_simulation/run_tool_simulation.py plan
python feedback_pipeline/run_feedback_pipeline.py prepare
```

Only if you approve the plan and cost:

```bash
python tool_simulation/run_tool_simulation.py live --approved
python feedback_pipeline/run_feedback_pipeline.py live --approved
```

The first runner permits at most 48 model requests and uses a $3 local estimate/reported-cost guard. The second permits at most 17 requests and uses a $0.50 guard, stopping on failed generation/compilation. Those local guards are not a substitute for a provider-side hard spending limit. Both runners operate on simulated tools. Public fixture live results would be a new experiment, not the private S13 result.

## Figures

The checked-in figures are generated from `data/rubric_results.json` and the documented pipeline:

```bash
python -m pip install 'matplotlib>=3.8,<4'
python scripts/make_figures.py
```

This does not run inference. The result chart displays each batch separately with its own denominator.
