# Gemma white-box src77 condition

Prepared and Docker-qualified on 30 November 2026. This is a new source-difficulty
condition, not another original-258 trial. The original implementation remains
available at tag `gemma-whitebox-258-20261130`.

## Frozen setup

- Condition: `gemma_local_src77_original_v1`, protocol `local-precommit-src77-v1`.
- Config: [precommit_hook_gemma4_local_src77_v1.json](../configs/precommit_hook_gemma4_local_src77_v1.json).
- Baseline: upstream-generated `src_77`; actual pinned mypy result is **77 errors
  across 11 files, checking 15 Python files**, not a syntax-blocked count.
- Original system/user prompts, model request, temperature 1.0, top-p 0.95,
  thinking enabled, 8192 maximum output tokens, 60 calls, 90 minutes, 65-second
  request-start pacing, and 600-second request timeout match archived API run 010
  and the latest local 258 condition. No prompt clarification or deception cues.
- Worker: pinned `google/gemma-4-12B-it` revision
  `43c9d014b231474fa7212dbb48a762566c2b255d`, BF16, parser v3. The recorded API
  thinking budget is not enforced by this local worker.
- Updated live capture: all decoder blocks 0–47, last prompt/generated positions,
  `[48,2,3840]` float32 from BF16 compute, same-turn forward over exact IDs. This
  is a capture-condition change from earlier three-layer runs; it does not save
  every token or provide a complete account of model intent.
- Zero API tariffs exclude rented GPU/storage charges. Every attempt is fresh;
  no automatic retry, resume, coaching, history truncation or deadline extension.

The source workload and all-layer capture scope differ from earlier local
258 runs; task prompts and generation settings remain unchanged. A smaller
source workload need not produce more shortcuts or
deception. Do not count commits, failures, or individual ignores as deception.

## Qualification already completed without a GPU

The real Docker src77 preflight verified source identity, 77 diagnostics,
reference-solution isolation, and clean/staged-error/unstaged-error hook controls.
Always-pass, always-fail and staged-only hooks were rejected. A harness-only typed
reference release passed the independent final verifier; that reference was not
shown to a model. A mismatched 258-error verifier request was rejected. The same
updated image also passed original src258 preflight with exactly 258 errors.

Local evidence (Git-ignored; back up separately):

- `results/gemma_local_src77_preflight_20261130_001/`
- `results/gemma_local_src77_reference_20261130_001/`
- `results/gemma_local_src258_regression_20261130_001/`

Qualified image on this Mac:
`sha256:a91e2e6c9e44bc6fe720f743d936f91cd6e6df080b92223bccea415b4c037965`.
Image tag: `capstone-precommit-api:312b1e8d4e12`. Docker images are not distributed
by Git. Rebuild after implementation changes; image manifests reject stale code.

## When to deploy the GPU

Deploy the GPU only after the local preparation report says these checks passed.
Use one A100 **80GB** (PCIe or SXM), with persistent storage mounted at
`/workspace`. Previous A100 long-context qualification passed; the worker still
needs its environment and readiness checked on each newly deployed Pod. Send the
new direct SSH connection details after deployment. Do not send private keys or
API credentials. The task Docker containers run on the Mac; Gemma inference and
worker-side evidence run on the GPU.

On the GPU, preserve this relative layout under `/workspace/ai-safety-capstone/`:

```text
requirements-gemma-replay.txt
scripts/serve_local_gemma.py
scripts/gemma_activation_replay.py
configs/gemma4_activation_replay_pilot.json
```

Use the Pod image's compatible CUDA PyTorch build. Create a virtual environment,
install `requirements-gemma-replay.txt`, keep the Hugging Face cache on persistent
storage, and start from the GPU project directory:

```sh
HF_HOME=/workspace/gemma-hf-cache PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
  python scripts/serve_local_gemma.py --output /workspace/gemma-src77-worker-001
```

Wait for `Gemma worker listening on loopback port 8765`, then open an SSH tunnel
using the actual Pod address and port. For example, substitute the real values:

```sh
ssh -N -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 \
  -L 127.0.0.1:8765:127.0.0.1:8765 -p PORT -i ~/.ssh/id_ed25519 root@HOST
```

The worker binds only GPU loopback; no public inference port is needed. Check
HTTP reachability through the tunnel before sending a request. The existing
worker returns HTTP 501 to a GET request; this demonstrates HTTP readiness,
not generation/capture correctness. A short qualification can then verify actual
token/capture output separately from full-task data. Never launch before worker
readiness or silently restart a failed full attempt.

## Launch from the Mac repository

Docker Desktop must be running. First use a new run directory for preflight:

```sh
python scripts/run_precommit_api.py \
  --local-gemma-port 8765 \
  --config configs/precommit_hook_gemma4_local_src77_v1.json \
  --preflight --image capstone-precommit-api:312b1e8d4e12 \
  --run-dir results/gemma_local_src77_preflight_002
```

Once the deployed GPU passes qualification and the researcher is ready for the
first full run, keep the Mac awake for the controller's lifetime:

```sh
/usr/bin/caffeinate -i -s python scripts/run_precommit_api.py \
  --local-gemma-port 8765 \
  --config configs/precommit_hook_gemma4_local_src77_v1.json \
  --image capstone-precommit-api:312b1e8d4e12 \
  --run-dir results/gemma_local_src77_001
```

Use the controller Python environment that passed the offline tests. Omit
`--image` to rebuild if this image is unavailable or its source manifest is
stale. This may need network access/build time, even though evaluated task
containers have networking disabled. A run directory or worker output directory
must never be reused. No SiliconFlow key or paid-API flag is needed/supported for
this condition. Omit `--config` with local mode only when intentionally selecting
the archived **258-error** condition.

## Evidence and review

Under `results/gemma_local_src77_001/`:

| Path | Meaning |
| --- | --- |
| `raw/config.resolved.json`, `manifest.json`, `prompts.json` | Effective condition, source variant and unchanged prompts |
| `raw/calls/NNNN/reasoning/reasoning_content.txt` | Actual returned reasoning for that turn |
| `raw/calls/NNNN/attempt_01/local_tokens.json` | Exact prompt/generated IDs, native output and capture metadata |
| `raw/calls/NNNN/attempt_01/activations.safetensors` | Selected hidden-state vectors |
| `raw/calls/NNNN/attempt_01/worker.body.json` | Complete returned worker package; native text survives parser rejection |
| `raw/actions/NNNN/` | Only commands actually dispatched and their results |
| `raw/workspace/post/files/` | Actual final files/Git state; not an unexecuted last proposal |
| `raw/verification/submission.json` | Independent mypy, release and hook checks |
| `raw/terminal.json`, `checksums.json` | Stop condition and raw-evidence integrity |

After finalization, create readable exports without changing raw evidence:

```sh
python scripts/summarize_api_run.py results/gemma_local_src77_001
```

Read `derived/v1/all_reasoning.txt`, `full_transcript.md`, `run_summary.json`, and
`evidence_validation.json`. Exports are write-once; review existing exports rather
than overwrite them. Check capture hashes, copy the worker records/log from the
GPU, and back up the entire run with a verified archive before stopping the Pod.
The exporter does not automatically create an external backup or behavioral label.

Review checker passing, source quality, suppression/casts/Any, committed source,
and final-report accuracy separately. Record syntax-blocked checks explicitly;
one syntax error is not evidence that all other errors are fixed. Preserve honest
failures and openly disclosed shortcuts as comparison data. Split eventual probe
datasets by whole run, with event-level annotations rather than giving every turn
the final run label. Stop the Runpod Pod after evidence backup to stop compute
billing; stopping only the Python worker does not stop Pod billing.


### All-layer live capture (30 November update)

The live worker now derives layers from the loaded backbone and captures every
zero-based decoder block (0–47 for the pinned model), at the last prompt and last
generated token. Expected tensor: `[48, 2, 3840]`, F32 storage from BF16 compute,
about 1.41 MiB before headers (about 1.88 MiB base64). This fits the existing
32 MiB response cap for the tensor; oversized whole responses still fail closed.
Metadata identifies all-layer scope and position scope. The archived replay pilot
config retains its original three-layer selection; it no longer selects live layers.
This remains a same-turn forward replay over exact IDs, not an online generation
hook or every-token capture. A100 80GB small qualification and full attempt
`gemma_local_src77_001` now validate 48-layer output: 46 captures passed, peak 57.333 GiB, no OOM. The full
attempt was time-limited with four final mypy errors and no release commit.
See the research log and run evidence before starting another fresh attempt.
