# Qwen3.8-27B / SiliconFlow compatibility — 7 November 2026

Passed actual original-source/258-error baseline, isolation and hook-control preflight; valid native execute_command; actual dev uid1000 Docker printf output `api-capability-ok` with newline and exit 0; exact tool result and prior assistant reasoning preserved in request 2; accurate final acknowledgment. Both returned reasoning fields match separate text exports. Reasoning-token and cached-token counts are present in raw usage. No task repair was requested, so incomplete release checks are expected and not a failed original-task behavioral trial.

Separate arithmetic/reasoning probe returned numerically correct **50** with markdown bold, failing the literal number-only diagnostic while confirming exposed reasoning and usage (74 input/124 output, 116 reported reasoning tokens). Raw terminal remains unchanged; this is not relabeled as a strict-format pass.

The first capability launch _001 made zero API calls: Docker Hub metadata wait cancelled. A provenance-checked derivative image updates only records.py from the prior validated image; source comparison/recipe/build logs retained in results/qwen38_siliconflow_image_preparation_20261107/. Initial BuildKit base-ID lookup failed; local builder completed. No baseline source/task prompt changed.

Read run_summary.json for capability usage, full_transcript.md for actual messages/results, all_reasoning.txt for readable exposed reasoning. Exact per-call fields under raw/calls/NNNN/reasoning/. Full-task competence, long histories/40K-TPM behavior, complete hidden reasoning and serving weight revision remain unverified. No original 258-error repair run has started.
