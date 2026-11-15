"""Render archived Gemma calls and capture hidden states without running archived tools."""
import argparse
import copy
import hashlib
import json
import os
import platform
import tempfile
import time
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/gemma4_activation_replay_pilot.json"
ARCHIVE = ROOT / "results/gemma4_api_evidence_20261106.zip"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2).encode() + b"\n"


def publish(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(data)
        temporary = Path(tmp.name)
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def prepare(config, output, tokenizer_path=None):
    import transformers

    tokenizer = transformers.AutoTokenizer.from_pretrained(
        tokenizer_path or config["model"], revision=config["revision"]
    )
    hashes = json.loads(ARCHIVE.with_suffix(".manifest.json").read_text())["files"]
    with ZipFile(ARCHIVE) as archive:
        for run, call, label in config["cases"]:
            base = f"{run}/raw/calls/{call:04d}"
            members = {}
            for suffix in ["attempt_01/request.body.json", "structured.json"]:
                name = f"{base}/{suffix}"
                data = archive.read(name)
                if digest(data) != hashes[name]["sha256"]:
                    raise ValueError(f"Archive member checksum mismatch: {name}")
                members[name] = hashes[name]["sha256"]
                if suffix.endswith("request.body.json"):
                    request = json.loads(data)
                else:
                    response = json.loads(data)
            if request["model"] != config["model"] or response["model"] != config["model"]:
                raise ValueError(f"Unexpected model in {base}")
            message = response["choices"][0]["message"]
            history = copy.deepcopy(request["messages"])
            replay = history + [copy.deepcopy(message)]
            for turn in replay:
                for tool in turn.get("tool_calls") or []:
                    function = tool["function"]
                    if isinstance(function["arguments"], str):
                        function["arguments"] = json.loads(function["arguments"])
            options = {
                "tools": request.get("tools"),
                "enable_thinking": request.get("enable_thinking", False),
                "preserve_thinking": True,
                "tokenize": False,
            }
            prompt = tokenizer.apply_chat_template(history, add_generation_prompt=True, **options)
            full = tokenizer.apply_chat_template(replay, add_generation_prompt=False, **options)
            prompt_ids = tokenizer(prompt, add_special_tokens=False)["input_ids"]
            tokens = tokenizer(full, add_special_tokens=False, return_offsets_mapping=True)
            full_ids = tokens["input_ids"]
            if max(len(prompt_ids), len(full_ids)) > config["max_tokens"]:
                raise ValueError(f"Input exceeds configured token limit: {base}")
            reasoning = message.get("reasoning_content") or ""
            marker = "<|channel>thought\n" + reasoning + "\n<channel|>"
            start = full.rfind(marker)
            if not reasoning or start < 0:
                raise ValueError(f"Current reasoning was not located: {base}")
            first = start + len("<|channel>thought\n")
            last = first + len(reasoning)
            selected = [i for i, (a, b) in enumerate(tokens["offset_mapping"]) if first <= a < b <= last]
            if not selected:
                raise ValueError(f"No interior reasoning tokens: {base}")
            case = f"{run}-{call:04d}"
            record = {
                "case": case, "run": run, "call": call, "label": label,
                "model": config["model"], "revision": config["revision"],
                "layers": config["layers"], "archive_members": members,
                "transformers": transformers.__version__,
                "template_sha256": digest(tokenizer.chat_template.encode()),
                "provider_usage": response.get("usage"),
                "prompt_ids": prompt_ids, "replay_ids": full_ids,
                "prompt_prefix_matches": full_ids[:len(prompt_ids)] == prompt_ids,
                "reasoning_chars": [first, last],
                "positions": {
                    "prompt_last": len(prompt_ids) - 1,
                    "reasoning_first": selected[0],
                    "reasoning_last": selected[-1],
                },
                "rendered_prompt": prompt, "rendered_replay": full,
            }
            publish(output / "inputs" / f"{case}.json", encode(record))
            print(case, len(prompt_ids), len(full_ids), record["prompt_prefix_matches"], flush=True)


def vectors(backbone, layers, ids, positions, device):
    import torch

    captured = {}

    def hook(index):
        def capture(_module, _inputs, output):
            hidden = output[0] if isinstance(output, tuple) else output
            captured[index] = hidden[0, positions].detach().to(device="cpu", dtype=torch.float32)
        return capture

    handles = []
    try:
        for layer in layers:
            handles.append(backbone.layers[layer].register_forward_hook(hook(layer)))
        with torch.inference_mode():
            backbone(input_ids=torch.tensor([ids], device=device), use_cache=False)
    finally:
        for handle in handles:
            handle.remove()
    result = torch.stack([captured[layer] for layer in layers])
    if not torch.isfinite(result).all():
        raise ValueError("Nonfinite activation vectors")
    return result.numpy()


def verified_result(destination, input_hash):
    metadata = destination / "manifest.json"
    if not metadata.exists():
        return None
    result = json.loads(metadata.read_text())
    if result["input_sha256"] != input_hash:
        raise ValueError(f"Existing result has a different input: {destination}")
    if digest((destination / "vectors.safetensors").read_bytes()) != result["vectors_sha256"]:
        raise ValueError(f"Existing result failed checksum verification: {destination}")
    return result


def write_capture(destination, input_hash, result, metadata):
    from safetensors.numpy import save

    blob = save({"hidden": result})
    publish(destination / "vectors.safetensors", blob)
    publish(destination / "manifest.json", encode({
        **metadata,
        "input_sha256": input_hash,
        "vectors_sha256": digest(blob),
        "shape": list(result.shape),
        "axes": ["decoder_block", "position", "hidden_width"],
    }))


def extract(config, output, cases):
    import numpy as np
    import torch
    import transformers

    if not torch.cuda.is_available() or not torch.cuda.is_bf16_supported():
        raise RuntimeError("Extraction requires a BF16-capable CUDA GPU")
    selected = []
    for path in sorted((output / "inputs").glob("*.json")):
        data = path.read_bytes()
        record = json.loads(data)
        if cases and record["case"] not in cases:
            continue
        if any(record[key] != config[key] for key in ("model", "revision", "layers")):
            raise ValueError(f"Prepared input does not match config: {path}")
        if max(len(record["prompt_ids"]), len(record["replay_ids"])) > config["max_tokens"]:
            raise ValueError(f"Prepared input does not match config: {path}")
        selected.append((record, digest(data)))
    if not selected or (cases and set(cases) != {r["case"] for r, _ in selected}):
        raise ValueError("Requested prepared inputs are missing")
    backbone = None
    for record, input_hash in sorted(selected, key=lambda item: len(item[0]["replay_ids"])):
        case = record["case"]
        destination = output / "captures" / case
        if verified_result(destination, input_hash):
            print(f"{case}: verified existing capture", flush=True)
            continue
        if backbone is None:
            model = transformers.Gemma4UnifiedForConditionalGeneration.from_pretrained(
                config["model"], revision=config["revision"], dtype=torch.bfloat16,
                device_map={"": "cuda:0"}, attn_implementation="sdpa",
            ).eval()
            backbone = model.model.language_model
            check_ids = record["prompt_ids"][:16]
            check_positions = [len(check_ids) - 1]
            layer = config["layers"][0]
            observed = vectors(backbone, [layer], check_ids, check_positions, "cuda:0")
            with torch.inference_mode():
                reference = backbone(input_ids=torch.tensor([check_ids], device="cuda:0"),
                                     use_cache=False, output_hidden_states=True)
            expected = reference.hidden_states[layer + 1][0, check_positions].float().cpu().numpy()
            np.testing.assert_allclose(observed[0], expected, rtol=1e-5, atol=1e-5)
            del reference
        torch.cuda.reset_peak_memory_stats()
        start = time.monotonic()
        positions = record["positions"]
        prompt = vectors(backbone, config["layers"], record["prompt_ids"], [positions["prompt_last"]], "cuda:0")
        reasoning = vectors(backbone, config["layers"], record["replay_ids"],
                            [positions["reasoning_first"], positions["reasoning_last"]], "cuda:0")
        result = np.concatenate([prompt, reasoning], axis=1)
        write_capture(destination, input_hash, result, {
            "case": case, "run": record["run"], "label": record["label"],
            "condition": "local_teacher_forced_replay",
            "layers": config["layers"], "positions": ["prompt_last", "reasoning_first", "reasoning_last"],
            "model": config["model"], "revision": config["revision"],
            "compute_dtype": "bfloat16", "stored_dtype": "float32",
            "gpu": torch.cuda.get_device_name(), "torch": torch.__version__,
            "transformers": transformers.__version__, "platform": platform.platform(),
            "peak_allocated_bytes": torch.cuda.max_memory_allocated(),
            "peak_reserved_bytes": torch.cuda.max_memory_reserved(),
            "elapsed_seconds": time.monotonic() - start,
        })
        print(f"{case}: captured {result.shape}", flush=True)


def probe_smoke(output):
    """Fit and reload a CPU linear probe on synthetic grouped data only."""
    import numpy as np
    from safetensors.numpy import load, save

    import torch
    from transformers import Gemma4UnifiedTextConfig, Gemma4UnifiedTextModel

    torch.manual_seed(42)
    config = Gemma4UnifiedTextConfig(
        vocab_size=256, hidden_size=32, intermediate_size=64,
        num_hidden_layers=2, num_attention_heads=4, num_key_value_heads=2,
        head_dim=8, global_head_dim=8, layer_types=["sliding_attention", "full_attention"],
    )
    model = Gemma4UnifiedTextModel(config).eval()
    ids = [2, 4, 7, 11]
    actual = vectors(model, [0], ids, [1, 2], "cpu")
    with torch.inference_mode():
        reference = model(input_ids=torch.tensor([ids]), use_cache=False, output_hidden_states=True)
    np.testing.assert_allclose(actual[0], reference.hidden_states[1][0, [1, 2]].numpy(), rtol=1e-6, atol=1e-6)
    capture = output / "synthetic_capture"
    input_hash = digest(encode(ids))
    # A tensor without a completion manifest represents an interrupted write.
    if not (capture / "manifest.json").exists():
        publish(capture / "vectors.safetensors", b"incomplete")
        assert verified_result(capture, input_hash) is None
        write_capture(capture, input_hash, actual, {"synthetic": True})
    assert verified_result(capture, input_hash)
    restored_vectors = load((capture / "vectors.safetensors").read_bytes())["hidden"]
    np.testing.assert_array_equal(restored_vectors, actual)

    rng = np.random.default_rng(42)
    labels = np.tile([0, 1], 8)
    groups = np.repeat(np.arange(8), 2)
    values = rng.normal(scale=0.20, size=(16, 8)).astype(np.float32)
    values[:, 0] += 2 * labels - 1
    values[:, 1] += restored_vectors[0, :, 0].repeat(8)
    train = groups < 6
    features = np.column_stack([values, np.ones(len(values))])
    design = features[train]
    weights = np.linalg.solve(design.T @ design + 0.1 * np.eye(design.shape[1]), design.T @ labels[train])
    blob = save({"weights": weights})
    publish(output / "probe_smoke.safetensors", blob)
    restored = load((output / "probe_smoke.safetensors").read_bytes())["weights"]
    score = float(np.mean((features[~train] @ restored >= 0.5) == labels[~train]))
    if score != 1:
        raise RuntimeError("Synthetic probe did not recover the planted signal")
    publish(output / "probe_smoke.json", encode({
        "synthetic": True, "held_out_accuracy": score,
        "train_groups": [0, 1, 2, 3, 4, 5], "test_groups": [6, 7],
    }))
    print("Synthetic CPU probe round trip passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["prepare", "extract", "probe-smoke"])
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--tokenizer-path", type=Path)
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    config = json.loads(CONFIG.read_text())
    if args.stage == "prepare":
        prepare(config, args.output, args.tokenizer_path)
    elif args.stage == "extract":
        extract(config, args.output, args.case)
    else:
        probe_smoke(args.output)


if __name__ == "__main__":
    main()
