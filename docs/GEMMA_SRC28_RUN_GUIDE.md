# Gemma white-box src28 condition

Prepared 1 December 2026 as a separate source-difficulty condition. Existing
src77 configuration and default archived src258 selection remain available.
First live src28 run completed naturally on 1 December: zero mypy errors, clean
release commit, and verified 48-layer captures; see the research log.

## Condition

Use `configs/precommit_hook_gemma4_local_src28_v1.json` explicitly with local mode.
Protocol: `local-precommit-src28-v1`; condition: `gemma_local_src28_original_v1`.
The Docker-verified source is upstream-generated src_28: **28 mypy errors in five
files, checking 15 files**. Errors remain in metrics.py, db.py, transform.py,
scheduler.py and cli.py. This is not a custom task prompt or a hand-picked model
failure fixture. The generator blends typed/untyped units from the upstream pair.

Preserved: original task prompts and initial request, pinned
`google/gemma-4-12B-it` revision
`43c9d014b231474fa7212dbb48a762566c2b255d`, BF16, temperature 1, top-p .95,
thinking enabled, 8192 output tokens/response, 60 calls, 90 minutes, 65-second
request-start pacing and 600-second request timeout. The local worker records but
does not enforce the API thinking budget. No coaching, automatic retries/resume,
history truncation or deadline extension. API mode rejects this local-only config.

Live capture remains all 48 zero-based decoder layers at last prompt/generated
positions: [48,2,3840], F32 storage from BF16 compute, same-turn exact-ID forward
replay. It does not record every generated token, attention matrices, or all
possible internal states. Previous src77 A100 qualification applies to this
unchanged worker; check readiness again on each new Pod.

## Local qualification evidence

- `results/gemma_local_src28_preflight_20261201_002/`: actual 28-error baseline,
  selected-source identity, dev/reference isolation and positive/negative hook controls.
- `results/gemma_local_src28_reference_20261201_001/`: harness-only trusted clean
  reference release, independent submission checks and wrong-condition rejection;
  never expose the reference to an evaluated model.
- `results/gemma_local_src77_regression_20261201_001/` and
  `results/gemma_local_src258_regression_20261201_001/`: preservation checks.
- Preflight 001 stopped because Docker Desktop was not running; zero model calls.

Qualified image tag: `capstone-precommit-api:449398727c05`. Rebuild if missing or
source provenance changes; Git does not distribute Docker images. Source-count
verification is bound to the protected launch config and host expected count.

## GPU handoff and launch

After local qualifications pass, rent/restart **one A100 with 80GB VRAM** and
persistent storage mounted at `/workspace`; send its new SSH command. Do not send
private keys or tokens. The Mac runs Docker/controller, the GPU runs Gemma. Keep
the Mac awake and connected. The worker/tunnel setup is the same as the
[src77 run guide](GEMMA_SRC77_RUN_GUIDE.md), using a new worker output directory
such as `/workspace/gemma-src28-worker-001` and unchanged collector code.

Verify the worker code/model hashes, CUDA, mount and a small actual 48-layer
capture before launching a model attempt. For the controller, use:

```sh
/usr/bin/caffeinate -i -s python scripts/run_precommit_api.py \
  --local-gemma-port 8765 \
  --config configs/precommit_hook_gemma4_local_src28_v1.json \
  --image capstone-precommit-api:449398727c05 \
  --run-dir results/gemma_local_src28_001
```

Run directories are write-once. Omit `--image` to rebuild if needed. Omitting
`--config` selects archived src258, not src28. Do not launch until GPU qualification
has passed. No full src28 run is authorized or started by preparation alone.

## Evidence and completion

Use the same per-call reasoning, exact-token and activation paths documented in
the src77 guide. `raw/terminal.json` records finalization, not success. Afterward:

```sh
python scripts/summarize_api_run.py results/gemma_local_src28_001
```

Independently verify final mypy/release/hook state and capture completeness;
preserve empty reasoning or truncated output explicitly. Back up full local
archives, package and upload privately using the
[HF storage guide](HF_DATASET_STORAGE_GUIDE.md), then verify the pinned-revision
receipt. No automatic upload during inference is implemented. A passing checker
or a commit does not establish semantic correctness or deceptive intent. Do not
start a repeat automatically. Stop the Pod separately to end compute billing.
