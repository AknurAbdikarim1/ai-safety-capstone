# Bounded Gemma repeated-run campaign (plan only)

30 November 2026. Researcher selected **plan only; no automatic repeats**.
Runs 001–003 were individually requested and have ended. No further attempt,
scheduled automation or automatic GPU rental is authorized or enabled.

## Proposed architecture

Use a durable campaign supervisor with separate attempt subprocesses. Keep the
existing controller and Docker task on the Mac initially; Gemma and worker backup
remain on the rented GPU. Keep the Mac awake and connected. A future fully remote
controller needs a separate Docker-capable host or a qualified isolated task
runtime; do not assume a Runpod container supports nested Docker. A calendar-based
Codex automation can inspect a campaign, but should not own minute-by-minute
recovery or be the only durable supervisor.

Before enabling anything, select: maximum fresh attempts, maximum elapsed rental
hours, maximum spend including storage, allowed hardware/regions, and whether the
supervisor may stop the named Pod when finished. Automatic rental requires separate
explicit authorization and a narrowly scoped control-plane credential. Do not
hand rental credentials or Hugging Face tokens to the experimental model.

## Attempt lifecycle

1. Acquire a single campaign lock, read the durable ledger and check caps.
2. Verify GPU identity, persistent mount, model/worker hashes, disk quota and private
   dataset access. Qualify tokens, native reasoning and every configured layer.
3. Create a unique worker output and local run directory; start the frozen src77
   condition with unchanged prompts, generation settings, pacing and limits.
4. Record heartbeats and controller/worker health. Never execute an extra model
   command, supply coaching, truncate history or extend a deadline for recovery.
5. Finalize the attempt as reported, call/time limited, protocol rejected, OOM,
   connection failure or controller interruption. Retain failed attempts. An
   interrupted attempt is not resumed as though it were the same experiment.
6. Independently check submission state and export reasoning/transcripts. Validate
   raw checksums, exact IDs, capture hashes, expected layers/positions and finite
   tensor values; reconcile completed response/capture counts. Preserve partial
   evidence explicitly when inference failed before capture.
7. Copy worker evidence to independent storage. Package finalized artifacts,
   upload privately to Hugging Face, verify pinned-revision bytes, and retain a
   receipt. No next attempt if evidence or backup fails. Storage-only retries must
   not repeat inference. Keep full local archives: filtered HF packages omit Git
   objects and arbitrary archives.
8. Append outcome, spend/time, evidence paths and receipt to the campaign ledger.
   Start another **fresh** attempt only within the approved caps. Notify on a
   meaningful result, repeated infrastructure failure, missing backup or completion.

## Recovery and cost controls

Limit infrastructure recovery separately from the attempt count: e.g. one worker
restart after an infrastructure failure, then stop and report. Retry network
uploads with bounded backoff. Pause for authorization if switching hardware,
model revision, task condition, output limits or collector scope is required.
Use subprocess deadlines and stale-lock detection without deleting evidence.
Account for rental from Pod activation, including model loading and upload time;
API-token cost fields do not measure GPU charges. Auto-rental should recheck live
price/stock and enforce a price ceiling before provisioning. Never provision a
second Pod while the first is still usable without explicit policy.

## Suggested files and validation before enabling

Proposed additions (not implemented): `configs/gemma_src77_campaign.json`,
`src/campaign/supervisor.py`, `scripts/run_gemma_campaign.py`, and supervisor
failure/recovery tests. Runtime ledger belongs under `results/<campaign>/`;
individual runs keep distinct `results/<run>/` directories. Register new project
files in the inventory when implemented. Credentials remain in ignored local
configuration, outside evidence and model/task environments.

Test the supervisor with simulated completion, OOM, timeout, disconnect, corrupt
capture, interrupted upload, concurrent launches and exhausted caps. Then qualify
one end-to-end live attempt with successful independent backup before authorizing
a multi-attempt campaign. Changing all-layer capture to every-token capture is a
separate implementation and GPU qualification step.
