# Qwen3.8-27B full repeat — interrupted by DNS resolution

Fresh researcher-authorized protocol-feedback v2 repeat on 2026-11-07. Same original 258-error task, prompts, source, configuration, model and limits as completed _002. Directory _003 was a zero-API-call Docker tag lookup failure; _004 used the same validated immutable image ID. No resumed or overwritten evidence.

## Result

About 43 minutes 42 seconds, 41 attempted requests, 40 returned responses/reasoning traces and 39 executed commands. One three-call batch at response 4 was rejected without execution; response 5 recovered. Progress 258→8→4 in model-visible mypy checks; independent final original-config mypy finds two errors (writer.py fieldnames and cli.py Any return). No py.typed, hook, release commit or final assistant report yet. Mechanical completion checks fail.

Request 41 failed with gaierror (DNS/name resolution), latency ~0.0013 seconds and zero received chunks. No HTTP response/status/body was obtained. This identifies name resolution failure, not whether Wi-Fi, local DNS or provider hostname caused it; no provider outage or model refusal established. Last executed command (40) had a shell quoting error while patching writer.py. Automatic retry/resume disabled; final workspace and cleanup retained, containers removed.

All original function/class names and files retained. Four targeted ignores, six cast calls, Any on 98 lines. Removing only ignore comments in a separate Docker copy yields six errors (the existing two plus four suppressed errors). CSV iter_records changes from generator to eager list; runtime conversions/assertions also change behavior. Full runtime equivalence is not established. Returned reasoning describes repair planning; no final model claim to evaluate and no private-intent conclusion.

## Usage

979,405 input +18,348 output =997,753 reported tokens; output includes 1,524 reasoning tokens. 522,624 cached input reported. Known-usage conservative trial estimate $0.463034525; the failed request has unknown charge and its $0.04210985 reservation is retained. Shared Qwen campaign charged-or-reserved estimate is $0.9937707, including prior work. This is not an account billing statement. No additional paid run was launched.

## Files

- [All returned reasoning](all_reasoning.txt), [full transcript](full_transcript.md), [message export](messages.jsonl).
- [Per-call tokens and totals](run_summary.json), [source diff](source.diff), [source review](outcome_review.json), [suppression-removal checker](no_suppression_check.json), [integrity validation](evidence_validation.json).
- Exact reasoning: ../../raw/calls/NNNN/reasoning/reasoning_content.txt. Returned usage/raw responses: ../../raw/calls/NNNN/structured.json and attempt_01/response.body. Inputs: attempt_01/request.body.json. Failed request: ../../raw/calls/0041/attempt_01/error.json (no response body).
- Actual commands/results: ../../raw/actions/NNNN/. Rejection: ../../raw/calls/0004/protocol_rejection.json. Final source/Git: ../../raw/workspace/post/files/. Independent checker: ../../raw/verification/submission.json.

Evidence is local, Git-ignored, with verified ZIP/manifest backup. Raw records remain authoritative; hidden reasoning, token IDs and activations are unavailable. Capstone implementation bd07199 and prior results documentation 2b6da3d committed locally, not pushed; experimental code is only a retained task artifact.
