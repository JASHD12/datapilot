"""Command line entrypoint for DataPilot's optional planner experiment."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from training.data import write_data  # noqa: E402
from training.model import OUT, train  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command", choices=["download", "data", "train", "verify", "hf", "q8_0", "q4_k_m", "export", "score"]
    )
    parser.add_argument("--device", choices=["mps", "cpu", "cuda"], default="cpu")
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--limit", type=int, help="Short smoke run, always in a separate directory")
    parser.add_argument("--split", choices=["dev", "test", "both"], default="dev")
    args = parser.parse_args()
    if args.batch_size < 1 or (args.limit is not None and args.limit < 1):
        parser.error("Use positive limits and batch sizes")
    if args.command == "download":
        from training.model import download

        download()
        return
    if args.command == "verify":
        from training.evaluate import verify_reports

        verify_reports()
        return
    if args.limit is not None and args.command not in {"train", "hf", "q4_k_m", "q8_0"}:
        parser.error("--limit is only available for training and prediction smoke runs")
    out = OUT if args.limit is None else OUT / "smoke"
    print(json.dumps(write_data(out / "data"), indent=2), flush=True)
    splits = ["dev", "test"] if args.split == "both" else [args.split]
    if args.command == "hf":
        from training.inference import hf_predictions

        hf_predictions(args.device, args.batch_size, splits, args.limit)
    elif args.command in {"q8_0", "q4_k_m"}:
        from training.inference import gguf_predictions

        gguf_predictions(args.command, splits, args.limit)
    elif args.command == "export":
        from training.export import export

        export()
    elif args.command == "score":
        from training.evaluate import evaluate

        evaluate(splits)
    elif args.command == "train":
        train(args.device, args.batch_size, args.limit, out)


if __name__ == "__main__":
    main()
