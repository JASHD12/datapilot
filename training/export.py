"""Merge PEFT weights and run the pinned llama.cpp converter and quantizer."""

import json
import subprocess
import sys
from pathlib import Path

from training.model import OUT, ROOT, digest, load_model

LLAMA_REVISION = "299f5d782c8ffd7195a1ed6a6d5561f759beb07e"  # release b6980
LLAMA = ROOT / "training/artifacts/llama.cpp"


def run(*args):
    subprocess.run([str(x) for x in args], check=True)


def export():
    from peft import PeftModel

    revision = subprocess.check_output(["git", "-C", LLAMA, "rev-parse", "HEAD"], text=True).strip()
    if revision != LLAMA_REVISION:
        raise ValueError(f"Expected llama.cpp {LLAMA_REVISION}, got {revision}")
    binary = LLAMA / "build/bin/llama-quantize"
    if not binary.is_file():
        cmake = Path(sys.executable).parent / "cmake"
        run(
            cmake,
            "-S",
            LLAMA,
            "-B",
            LLAMA / "build",
            "-DLLAMA_CURL=OFF",
            "-DGGML_METAL=OFF",
            "-DGGML_OPENMP=OFF",
            "-DLLAMA_BUILD_TESTS=OFF",
            "-DLLAMA_BUILD_SERVER=OFF",
            "-DCMAKE_BUILD_TYPE=Release",
        )
        run(cmake, "--build", LLAMA / "build", "--target", "llama-quantize", "-j", "4")
    tokenizer, backbone = load_model("cpu")
    merged = PeftModel.from_pretrained(backbone, OUT / "adapter").merge_and_unload(safe_merge=True)
    merged.half().save_pretrained(OUT / "merged", safe_serialization=True)
    tokenizer.save_pretrained(OUT / "merged")
    f16 = OUT / "planner-f16.gguf"
    run(sys.executable, LLAMA / "convert_hf_to_gguf.py", OUT / "merged", "--outtype", "f16", "--outfile", f16)
    report = {"llama_cpp_revision": revision, "adapter_sha256": digest(OUT / "adapter/adapter_model.safetensors")}
    for variant in ["q8_0", "q4_k_m"]:
        dst = OUT / f"planner-{variant}.gguf"
        run(binary, f16, dst, variant.upper())
        report[variant] = {"sha256": digest(dst), "bytes": dst.stat().st_size}
    (OUT / "export.json").write_text(json.dumps(report, indent=2) + "\n")
