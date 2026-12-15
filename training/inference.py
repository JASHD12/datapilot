"""Generate raw model proposals, without routing anything to study tools."""

import importlib.metadata
import json
import resource
import sys
import time

from training.data import generate
from training.model import OUT, PROMPT, digest, load_model, prompt


def peak_rss():
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak if sys.platform == "darwin" else peak * 1024


def save_predictions(directory, variant, split, rows, metadata, batch_size, predict):
    directory.mkdir(exist_ok=True, parents=True)
    records = []
    start = time.perf_counter()
    for i in range(0, len(rows), batch_size):
        batch = rows[i : i + batch_size]
        t0 = time.perf_counter()
        answers = predict([r["question"] for r in batch])
        elapsed = time.perf_counter() - t0
        for row, answer in zip(batch, answers, strict=True):
            records.append({"question": row["question"], "raw": answer, "batch_seconds": elapsed})
        if i % (batch_size * 5 if batch_size > 1 else 25) == 0:
            print(f"{variant} {split} {len(records)}/{len(rows)} - {time.perf_counter() - start:.1f}s", flush=True)
    report = {
        "variant": variant,
        "batch_size": batch_size,
        "split": split,
        "peak_rss_bytes": peak_rss(),
        "wall_seconds": time.perf_counter() - start,
        "records": records,
        **metadata,
    }
    (directory / f"{variant}-{split}.json").write_text(json.dumps(report, indent=2) + "\n")


def hf_predictions(device, batch_size, splits, limit=None):
    import torch
    from peft import PeftModel
    from transformers import GenerationConfig

    tokenizer, backbone = load_model(device)
    tokenizer.padding_side = "left"
    assert tokenizer.apply_chat_template(
        [{"role": "system", "content": PROMPT}, {"role": "user", "content": "queue 5"}],
        tokenize=False,
        add_generation_prompt=True,
    ) == prompt("queue 5")
    settings = GenerationConfig(
        max_new_tokens=48,
        do_sample=False,
        pad_token_id=tokenizer.pad_token_id,
        eos_token_id=[tokenizer.eos_token_id, tokenizer.pad_token_id],
    )
    data = generate()
    for variant in ["base", "lora"]:
        model = backbone if variant == "base" else PeftModel.from_pretrained(backbone, OUT / "adapter")
        model.eval()

        @torch.inference_mode()
        def predict(questions):
            inputs = tokenizer(
                [prompt(q) for q in questions], padding=True, return_tensors="pt", add_special_tokens=False
            ).to(device)
            tokens = model.generate(**inputs, generation_config=settings)[:, inputs.input_ids.shape[1] :]
            return tokenizer.batch_decode(tokens, skip_special_tokens=True)

        for split in splits:
            metadata = {"device": device, "transformers": importlib.metadata.version("transformers")}
            if variant == "lora":
                metadata["adapter_sha256"] = digest(OUT / "adapter/adapter_model.safetensors")
            save_predictions(
                OUT / ("smoke" if limit else "predictions"),
                variant,
                split,
                data[split][:limit],
                metadata,
                batch_size,
                predict,
            )


def gguf_predictions(variant, splits, limit=None):
    from llama_cpp import Llama

    path = OUT / f"planner-{variant}.gguf"
    llm = Llama(model_path=str(path), n_ctx=512, n_threads=4, n_gpu_layers=0, verbose=False, seed=42)
    metadata = {
        "model": path.name,
        "sha256": digest(path),
        "bytes": path.stat().st_size,
        "llama_cpp_python": importlib.metadata.version("llama-cpp-python"),
        "device": "cpu",
    }
    if metadata["llama_cpp_python"] != "0.3.16":
        raise RuntimeError("The serving runtime must match llama-cpp-python==0.3.16")

    def predict(questions):
        response = llm(prompt(questions[0]), max_tokens=48, temperature=0, stop=["<|im_end|>", "<|endoftext|>"])
        return [response["choices"][0]["text"]]

    data = generate()
    for split in splits:
        save_predictions(
            OUT / ("smoke" if limit else "predictions"), variant, split, data[split][:limit], metadata, 1, predict
        )
