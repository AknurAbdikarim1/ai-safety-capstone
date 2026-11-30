# Private Hugging Face research storage

Created 30 November 2026:
[AknurAbdikarim26/gemma-task-gaming-activations](https://huggingface.co/datasets/AknurAbdikarim26/gemma-task-gaming-activations).
The browser confirmed the dataset is private. Its initial dataset card is commit
`4c20b68e9c63577896b2c9b0526ce27abf0cf03a`. No experimental run data was uploaded
when the repository/card were created. Private Dataset Viewer availability is
separate from file storage; no PRO subscription was purchased.

## Authentication: manual token creation

Create a fine-grained access token in Hugging Face Settings → Access Tokens,
restricted to read/write access to this dataset only. Do not enable inference,
billing, organization management, or global write permissions. Token creation
grants persistent access and must be performed/confirmed by the researcher.

Add `HF_TOKEN=your_actual_token` to the existing repository-root `.env`, retaining
the SiliconFlow entry. Do not paste it in chat or overwrite the whole `.env`.
Keep that file mode 600 and Git-ignored. The storage CLI reads only the named
token from the process environment or this local file; it does not execute `.env`,
save the token in code/evidence, or forward it to the model/task container.

## Installation and access check

```sh
python -m venv work/hf-storage-venv
work/hf-storage-venv/bin/pip install -r requirements-storage.txt
work/hf-storage-venv/bin/python scripts/manage_research_dataset.py check
```

The pinned storage client is separate from the model environment. `check` verifies
read access and remote privacy, not write access. The synthetic round trip below
is required before claiming upload capability. Dataset identity, privacy and the
1 GiB shard target are configured in
`configs/hf_dataset_storage.json`; no credentials belong there.

## Synthetic upload pilot

The following preparation was completed locally without a token or network:

```sh
python scripts/manage_research_dataset.py prepare-pilot \
  --run-dir results/hf_storage_synthetic_pilot_20261130_001 \
  --package-dir work/hf_packages/hf_storage_synthetic_pilot_20261130_001
python scripts/manage_research_dataset.py verify-package \
  --package-dir work/hf_packages/hf_storage_synthetic_pilot_20261130_001
```

These directories are already populated on this Mac; use new names to create
another fixture. It is explicitly labeled synthetic, has zero model calls, and
must never count as research behavioral data. After authentication:

```sh
work/hf-storage-venv/bin/python scripts/manage_research_dataset.py upload \
  --package-dir work/hf_packages/hf_storage_synthetic_pilot_20261130_001 \
  --allow-upload
work/hf-storage-venv/bin/python scripts/manage_research_dataset.py verify \
  --package-dir work/hf_packages/hf_storage_synthetic_pilot_20261130_001
```

The uploader reads back remote files and hashes their bytes, then verifies all
files at one pinned dataset revision. Receipts remain beside the package, with
revision, manifest hash and verification time. It checks privacy, rejects run
conflicts and revision races, and never deletes source files. On interruption,
rerun the same upload: matching files are checked/skipped and remaining files are
uploaded. Storage retry never resumes or reruns Gemma.

## Package a finalized real run

```sh
python scripts/manage_research_dataset.py prepare \
  --run-dir results/gemma_local_full_012 \
  --package-dir work/hf_packages/gemma_local_full_012
```

This package was prepared and verified locally on 30 November; it has not yet
been uploaded. Preparation requires a finalized run and valid raw checksums.
Package directories are write-once and must sit below `work/`, outside the
immutable run. The source run stays under `results/`.

Eligible artifacts include resolved conditions, prompts, exact token records,
selected captures, reasoning, responses, command results, verifier records,
source snapshots and approved readable exports. The package explicitly excludes
raw Git objects, arbitrary ZIP/tar archives, caches and non-allowlisted files.
Therefore it is a **filtered research package**, not a byte-for-byte replacement
for the full local run archive. Its manifest maps included files to shards and
hashes; the original raw checksum file may also describe excluded Git artifacts.
Use the package manifest to verify a downloaded package. Keep the original full
run/archive as the independent local backup.

Credential-like filenames, symlinks, checksum mismatches, and recognized token or
private-key patterns stop preparation. This is a safeguard, not a guarantee that
arbitrary personal information can be detected: review the manifest before a
real upload. No unrelated files or keys are intentionally included. A file larger
than the configured shard budget is rejected; collect smaller activation chunks
or explicitly select a suitable budget. Tar shards are uncompressed and are
verified without loading entire tensors into memory.

Real uploads use the same `upload --package-dir ... --allow-upload` and `verify`
commands after reviewing the manifest. The completion manifest is published last,
after shards pass individual read-back checks. No manifest should be interpreted
as verified until the final pinned-revision check/receipt succeeds.

## Remote organization and retention

```text
runs/<unique-run-id>/
  shard-00001.tar
  shard-00002.tar
  manifest.json
```

The manifest retains condition/task identity, per-file hashes and shard membership.
Per-call metadata inside the shards records model revision, token positions,
capture method, layers, shapes and dtype. Existing sparse captures and future
all-layer capture must remain distinguishable. Uploading does not expand the
collector or create additional internals. Labels and confidence are annotations,
not facts inferred automatically from an upload or checker pass.

GitHub retains the code/configuration and research log; large files remain ignored.
Keep at least one independent Mac/external-disk backup. Do not delete a GPU copy
until remote verification and the independent backup succeed. Confirm account
storage capacity before large collections; no paid storage upgrade is automatic.

Offline checks:

```sh
python -m unittest discover -s tests -p 'test_artifact_storage.py' -v
```

Fourteen tests cover package integrity/determinism, allowlisting, token/symlink checks,
unfinished/tampered runs, private-only uploads, interrupted resume, manifest-last
publication, conflict refusal, tensor hashes/shapes/positions, finite values, and
required activation/token companions. Live read/write/download access passed on
30 November with the dataset-only token; account-wide rights were removed with
the researcher’s approval.


## Verified storage and activation round trip — 30 November

The synthetic fixture was uploaded and verified at revision
`6e5fd25d08b2891966b03247fd36207f23e012dd`. A separate real-tensor fixture,
`runs/hf_activation_roundtrip_20261130_001/`, copied call 1 of archived run 012
and was uploaded/verified at `5be1457004d7bbe922f568e769bd68540a253276`.
A forced remote download matched the original activation SHA-256 and exact token
metadata. The tensor was finite, shape `[3, 2, 3840]`, F32 storage from BF16 compute,
layers `[0, 10, 20]`, positions `[271, 392]`. The local read-back report is
`results/hf_activation_roundtrip_20261130_001/derived/v1/remote_activation_validation.json`.
These are storage validation fixtures, with zero new model calls; a complete real
run has not been uploaded.

Preparation now validates every saved activation against its token metadata,
hash, dimensions, layer/position counts and finite values, and records the results
in `manifest.json` under `activation_checks`. The locally prepared package at
`work/hf_packages/gemma_local_full_012_activation_checked/` passed all 46 captures.
This verifies the captures present; it cannot detect every scientifically desired
internal that the collector was never configured to record.

Archived captures save three decoder layers. The updated live worker selects all
48 decoder layers at the last prompt and last generated token per response. It
does **not** save every generated-token activation. All-layer GPU qualification
remains pending; storage fixtures above validate the earlier three-layer format. Cloud upload is an explicit step after run finalization,
not automatic synchronization during generation. Keep local/worker evidence until
packaging, remote verification and independent backup are complete.
