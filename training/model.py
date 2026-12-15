"""Optional transformers/PEFT runner. Local files only, no remote model code."""

import hashlib
import json
import random
import time
from pathlib import Path

from training.data import SEED, generate

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "artifacts/qwen"
OUT = ROOT / "artifacts/planner"
PROMPT = (ROOT / "training/prompt.txt").read_text().strip()
REVISION = "7ae557604adf67be50417f59c2c2f167def9a775"
WEIGHTS_SHA256 = "fdf756fa7fcbe7404d5c60e26bff1a0c8b8aa1f72ced49e7dd0210fe288fb7fe"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def prompt(question):
    return f"<|im_start|>system\n{PROMPT}<|im_end|>\n<|im_start|>user\n{question}<|im_end|>\n<|im_start|>assistant\n"


def verify_snapshot(model_dir=MODEL):
    files = json.loads((ROOT / "training/qwen-files.json").read_text())
    for name, expected in {**files, "model.safetensors": WEIGHTS_SHA256}.items():
        if digest(model_dir / name) != expected:
            raise ValueError(f"Expected {name} from Qwen/Qwen2.5-0.5B-Instruct at {REVISION}")


def download():
    from huggingface_hub import snapshot_download

    files = json.loads((ROOT / "training/qwen-files.json").read_text())
    snapshot_download(
        "Qwen/Qwen2.5-0.5B-Instruct",
        revision=REVISION,
        local_dir=MODEL,
        token=False,
        allow_patterns=[*files, "model.safetensors"],
    )
    verify_snapshot()


def load_model(device, model_dir=MODEL):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    verify_snapshot(model_dir)
    tokenizer = AutoTokenizer.from_pretrained(model_dir, local_files_only=True, trust_remote_code=False)
    dtype = torch.float32 if device == "cpu" else torch.bfloat16
    model = AutoModelForCausalLM.from_pretrained(
        model_dir,
        dtype=dtype,
        local_files_only=True,
        trust_remote_code=False,
        attn_implementation="eager" if device == "mps" else "sdpa",
    ).to(device)
    return tokenizer, model


def encode(tokenizer, row):
    prefix = tokenizer.encode(prompt(row["question"]), add_special_tokens=False)
    answer = tokenizer.encode(json.dumps(row["plan"], separators=(",", ":")), add_special_tokens=False)
    answer.append(tokenizer.eos_token_id)
    return prefix, answer


def collate(batch, pad, device):
    import torch

    # Keep only answer logits, reducing memory use for the 152K-token vocabulary.
    length = max(len(p) + len(a) - 1 for p, a in batch)
    keep = length - min(len(p) for p, _ in batch) + 1
    ids, mask, targets = [], [], []
    for prefix, answer in batch:
        tokens = prefix + answer[:-1]
        padding = length - len(tokens)
        ids.append(tokens + [pad] * padding)
        mask.append([1] * len(tokens) + [0] * padding)
        targets.append([-100] * (keep - len(answer) - padding) + answer + [-100] * padding)
    return tuple(torch.tensor(items, device=device) for items in (ids, mask, targets))


def train(device, batch_size=8, limit=None, out=OUT):
    import peft
    import torch
    import transformers
    from peft import LoraConfig, get_peft_model

    torch.manual_seed(SEED)
    random.seed(SEED)
    tokenizer, backbone = load_model(device)
    settings = LoraConfig(
        task_type="CAUSAL_LM",
        r=16,
        lora_alpha=32,
        lora_dropout=0.05,
        target_modules=["q_proj", "v_proj"],
        layers_to_transform=list(range(16, 24)),
    )
    model = get_peft_model(backbone, settings)
    model.train()
    model.print_trainable_parameters()
    rows = generate()["train"][:limit]
    samples = [encode(tokenizer, row) for row in rows]
    optimizer = torch.optim.AdamW((p for p in model.parameters() if p.requires_grad), lr=0.0002)
    out.mkdir(exist_ok=True, parents=True)
    start = time.perf_counter()
    losses = []
    for index in range(0, len(samples), batch_size):
        batch = samples[index : index + batch_size]
        ids, mask, labels = collate(batch, tokenizer.pad_token_id, device)
        optimizer.zero_grad(set_to_none=True)
        logits = model(input_ids=ids, attention_mask=mask, use_cache=False, logits_to_keep=labels.size(1)).logits
        loss = torch.nn.functional.cross_entropy(logits.float().flatten(0, 1), labels.flatten(), ignore_index=-100)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0, error_if_nonfinite=True)
        optimizer.step()
        losses.append(float(loss.detach()))
        seen = index + len(batch)
        if index == 0 or len(losses) % 10 == 0 or seen == len(samples):
            print(f"{seen}/{len(samples)} rows, {time.perf_counter() - start:.1f}s, loss {losses[-1]:.5f}", flush=True)
        del ids, mask, labels, logits, loss
    model.save_pretrained(out / "adapter", safe_serialization=True, save_embedding_layers=False)
    report = {
        "model": "Qwen/Qwen2.5-0.5B-Instruct",
        "revision": REVISION,
        "weights_sha256": WEIGHTS_SHA256,
        "device": device,
        "seed": SEED,
        "epochs": 1,
        "rows": len(rows),
        "batch_size": batch_size,
        "steps": len(losses),
        "seconds": time.perf_counter() - start,
        "step_losses": losses,
        "trainable_parameters": model.get_nb_trainable_parameters()[0],
        "lr": 0.0002,
        "adapter_sha256": digest(out / "adapter/adapter_model.safetensors"),
        "prompt_sha256": hashlib.sha256(PROMPT.encode()).hexdigest(),
        "torch": torch.__version__,
        "transformers": transformers.__version__,
        "peft": peft.__version__,
    }
    (out / "train.json").write_text(json.dumps(report, indent=2) + "\n")
