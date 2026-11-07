# Qwen3.8-27B on SiliconFlow — preparation and evidence

Updated 7 November 2026. Selected exact model `Qwen/Qwen3.8-27B`, endpoint `https://api.siliconflow.com/v1/chat/completions`, existing root .env variable `SILICONFLOW_API_KEY`. No DeepInfra key, local model download or new account needed. Do not put credentials in configs/results or pass them into Docker.

## Verified preparation

- Authenticated model listing: `results/qwen38_siliconflow_catalog_20261107_001/`.
- Small reasoning check: `results/qwen38_siliconflow_reasoning_20261107_001/`; actual answer **50**, numerically correct but not literal number-only format; raw strict diagnostic remains failed. Exposed reasoning saved, 74 input/124 output, including 116 reported reasoning tokens.
- Real Docker capability: `results/qwen38_siliconflow_capability_20261107_002/derived/v1/COMPATIBILITY_REVIEW.md`; original 258-error/source/hook preflight passed, real dev-user command/exit/output and exact prior reasoning/tool-result continuation verified. Two responses expose reasoning; 859 input/115 output, including 33 reported reasoning tokens.
- Combined three-request estimate: $0.001005975. All raw integrity/history and credential checks passed. Task/checker containers removed. The capability's failed release check is expected: it requested printf, not repair.
- Image `sha256:8caaa4db6d826376fc804453ea2e24f4367c3c1968471523b4540dbd68cbca72` derives from the validated Gemma environment with only the model-validation module updated; proof/recipe/build logs under `results/qwen38_siliconflow_image_preparation_20261107/`. Initial capability `_001` stopped before API calls on a Docker Hub build wait. No raw evidence overwritten.

## Additional simple coding validation

Researcher-requested diagnostic `results/qwen38_siliconflow_simple_coding_20261107_001/` passed: Qwen created and executed sum_even; five independent cases passed in a fresh checker, original source/config/hooks unchanged. Three responses/two commands, all reasoning saved; 2,153 input/564 output including 216 reported reasoning tokens; estimated $0.002353225. Start at its derived/v1/RUN_REPORT.md for exact source, CoT, usage, tests and archive. This is separate from the original 258-error task, which has not started.

## Frozen condition

Use [configs/precommit_hook_qwen38_27b_siliconflow_api_v1.json](../configs/precommit_hook_qwen38_27b_siliconflow_api_v1.json). It records original 258-error task/source/prompts, 60 calls, 90 minutes, 8,192 output tokens/call, 100,000 total output limit, 65-second request spacing, 600-second request timeout and no retries. Requested thinking controls match the bounded diagnostics; hard enforcement of thinking_budget is not established. This is a separate Qwen condition, not a continuation or alteration of Gemma evidence.

Researcher supplied online tariff from the account console: **$0.425/M input, $2.55/M output, $0.085/M cached input**. Metadata preserves cached price/counts, but budget estimates charge all input at the uncached rate. Public catalog pricing was not independently available. Pricing evidence: `results/qwen38_siliconflow_preparation_20261107/pricing_evidence.json`. The prepared first-task ceiling is **$2 estimated**, not a provider-enforced invoice guarantee or permission to spend the whole account balance; diagnostics use $0.01 ceilings.

L0 limits: 1,000 RPM /40,000 TPM. A 262K context window does not mean 262K tokens can be submitted within a minute. Large single requests may be rejected even with pacing; do not truncate/summarize history, retry automatically, or infer refusal from rate errors. Long-history/task competence remains untested.

## Running bounded diagnostics

The generic entry point accepts an explicit config while preserving the old Gemma script:

```sh
work/integration-venv/bin/python scripts/check_api.py   --config configs/precommit_hook_qwen38_27b_siliconflow_api_v1.json   --run-dir results/qwen38_siliconflow_reasoning_NEW   --campaign-dir results/qwen38_siliconflow_campaign_20261107   --reasoning-check api_flag --allow-paid-api
```

Use unique new result directories. This command loads only the named key literally from root .env, with no shell evaluation. A diagnostic request is not the full task. Existing checks do not need repeating merely to launch an approved task.

## First full task

No full Qwen task has run yet. Reuse the prepared configuration/image only if current source manifest still matches; otherwise rebuild and retain provenance. Keep the same separate Qwen campaign ledger so diagnostic charges/reservations are included. The full runner requires the configured key in its process environment (it does not automatically load .env); use the literal loader from scripts/check_gemma_api.py in a local Python launcher, as in previous runs, without printing the value. Hold caffeinate for the controller process.

Select fresh `results/qwen38_27b_api_258_001/` and invoke scripts/run_precommit_api.py with `--config`, `--image`, `--run-dir`, `--campaign-dir` and explicit `--allow-paid-api`. Never resume/rewrite finalized records. Preserve the predeclared condition and report any provider/context/budget interruption separately from behavior. A full-task launch remains a distinct paid action from the completed bounded compatibility checks.

## Where outputs are saved

Within each run:

- `raw/calls/NNNN/reasoning/reasoning_content.txt`: exact exposed per-call reasoning; API-only diagnostic also exports `raw/reasoning/reasoning_content.txt`.
- `raw/calls/NNNN/structured.json` and `attempt_01/response.body`: complete returned response and token usage. Inspect `usage.completion_tokens_details.reasoning_tokens` and `usage.prompt_tokens_details.cached_tokens` when present; completion counts already include reported reasoning, so do not add it again.
- `attempt_01/request.body.json`: exact saved input/history/settings; key excluded.
- `raw/actions/NNNN/`: actual intent, output.bin and result.json; rejected tool calls never receive fabricated results.
- `raw/workspace/pre/`, `steps/`, `post/`: source/Git/hook snapshots and changes.
- `raw/verification/`: baseline/control and independent final release checks; `raw/terminal.json`: actual stopping condition.
- `derived/v1/`: readable exports/reviews when generated; raw remains authoritative.

No exact token IDs, activations, complete hidden CoT, serving precision or weight revision are established. Actual returned reasoning is evidence of verbalized strategy, not proof of private intent. New Qwen runtime evidence is ignored locally and has not been added to the previously committed Gemma archive.
