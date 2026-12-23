"""Reproduce the v2 retrieval experiment without editing the frozen v1 study."""

from __future__ import annotations

import argparse
import hashlib
import json
import resource
import sys
import time
from pathlib import Path

import numpy as np

from datapilot.analyst.retrieval import (
    METHODS,
    RERANK_FILES,
    RERANKER,
    REVISION,
    EvidenceIndex,
    corpus,
    fingerprint,
)
from datapilot.retrieval_study import (
    BROWSER_REVISION,
    download_model,
    fetch,
    ranking_metrics,
    select_threshold,
    summarize,
)

XQUAD_REV = "7d30520c717524000f0d9d2f9c10a069acd9d285"
XQUAD_SHA = {
    "en": "e4c57d1c9143aaa1c5d265ba5987a65f4e69528d2a98f29d6e75019b10344f29",
    "de": "990b5d746746ed65ed4702ea5f35f99ffa4e2f1c390c07d003642acd937916f9",
    "hi": "df2cce3532b37e9beb8979704b5c9a4bf874358f105395a298b89427b43b9d24",
}
FRONTEND = Path("frontend")


def get(path: Path, url: str, expected: str) -> bytes:
    source = path
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        source = path.with_suffix(path.suffix + ".partial")
        fetch(url, source)
    data = source.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Unexpected digest for {path.name}")
    if source != path:
        source.replace(path)
    return data


def run_cases(index, cases, method):
    rows = []
    for case in cases:
        started = time.perf_counter()
        order, score = index.rank(case["query"], method)
        duration = (time.perf_counter() - started) * 1000
        ids = [index.passages[i]["id"] for i in order]
        rows.append(
            {
                "id": case["id"],
                "split": case["split"],
                "answerable": case["answerable"],
                "top_score": score,
                "top_ids": ids,
                "latency_ms": round(duration, 3),
                "metrics": ranking_metrics(ids, case["relevant_ids"]) if case["answerable"] else {},
            }
        )
    return rows


def benchmark(index):
    cases = json.loads((FRONTEND / "retrieval-study.json").read_text())["cases"]
    methods = {}
    for method in METHODS:
        rows = run_cases(index, cases, method)
        dev = [r for r in rows if r["split"] == "dev"]
        test = [r for r in rows if r["split"] == "test"]
        threshold, tuning = select_threshold(dev)
        methods[method] = {
            "threshold": threshold,
            "tuning": tuning,
            "cases": rows,
            "p95_ms": float(np.percentile([r["latency_ms"] for r in rows], 95)),
        }
        for split, subset in [("dev", dev), ("test", test)]:
            methods[method][split] = {
                **summarize(subset, threshold),
                "false_accepts": sum(r["top_score"] >= threshold and not r["answerable"] for r in subset),
                "accepted_hits": sum(
                    r["top_score"] >= threshold and bool(r["metrics"].get("hit_rate_at_3")) for r in subset
                ),
            }
        print(method, methods[method]["dev"]["accepted_hits"], methods[method]["test"]["false_accepts"], flush=True)
    # Frozen tie order prioritizes cheaper methods. No held-out value is referenced here.
    selected = max(
        METHODS,
        key=lambda m: (
            methods[m]["dev"]["accepted_hits"] - 2 * methods[m]["dev"]["false_accepts"],
            methods[m]["dev"]["answerable"]["mrr_at_3"],
        ),
    )
    return {
        "schema_version": 2,
        "corpus_sha256": fingerprint(index.passages),
        "passages": len(index.passages),
        "encoder_revision": BROWSER_REVISION,
        "reranker_revision": REVISION,
        "selected": selected,
        "methods": methods,
        "selection": "Dev accepted hits minus twice false accepts, then dev MRR@3. Ties follow BM25, E5, RRF, rerank. Thresholds maximize balanced dev accuracy.",
        "scope": "Frozen EN/PT seed questions and judgments, 16 development and 24 test. New text may have unjudged relevance. Retrieval is not answer correctness.",
    }


def external(directory, index):
    by_language = {}
    aligned = None
    for language, digest in XQUAD_SHA.items():
        name = f"xquad.{language}.json"
        data = json.loads(
            get(directory / name, f"https://raw.githubusercontent.com/google-deepmind/xquad/{XQUAD_REV}/{name}", digest)
        )
        paragraphs = [p for a in data["data"] for p in a["paragraphs"]]
        passages = [{"id": str(i), "text": p["context"]} for i, p in enumerate(paragraphs)]
        pairs = sorted((q["id"], str(i), q["question"]) for i, p in enumerate(paragraphs) for q in p["qas"])
        ids = [(q, p) for q, p, _ in pairs]
        if len(pairs) != 1190 or len(passages) != 240 or (aligned is not None and aligned != ids):
            raise ValueError("Unexpected XQuAD alignment")
        aligned = ids
        search = EvidenceIndex(passages, encoder=index.encoder, reranker=index.reranker)
        assert search.encoder is not None
        vectors = search.encoder.encode([q for _, _, q in pairs], "query")
        # Same deterministic subset of aligned IDs in every language for expensive pairwise scoring.
        subset = sorted(range(len(pairs)), key=lambda i: hashlib.sha256(pairs[i][0].encode()).digest())[:60]
        results = {}
        for method in METHODS:
            rows = []
            for i, (_, parent, q) in enumerate(pairs):
                if method == "rerank" and i not in subset:
                    continue
                order, _ = search.rank(q, method, vectors[i])
                rows.append((i, ranking_metrics([passages[j]["id"] for j in order], [parent])))

            def mean_metrics(items):
                return {"n": len(items), **{k: float(np.mean([r[k] for _, r in items])) for k in items[0][1]}}

            results[method] = {"aligned_60": mean_metrics([r for r in rows if r[0] in subset])}
            if method != "rerank":
                results[method]["all"] = mean_metrics(rows)
        by_language[language] = results
        print("XQuAD", language, results["e5"]["all"], flush=True)
    return {
        "revision": XQUAD_REV,
        "sha256": XQUAD_SHA,
        "results": by_language,
        "scope": "1190 aligned question IDs per language, 240 parent paragraphs per language. Monolingual retrieval, no negative examples, no tuning. Reranking only on the same first 60 IDs by SHA-256 per language. Compare aligned_60 across all methods.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path("artifacts"))
    parser.add_argument("--download-models-only", action="store_true")
    parser.add_argument("--xquad", action="store_true")
    args = parser.parse_args()
    download_model(args.directory / "e5")
    for filename, digest in RERANK_FILES.items():
        get(
            args.directory / "rerank" / filename,
            f"https://huggingface.co/{RERANKER}/resolve/{REVISION}/{filename}",
            digest,
        )
    if args.download_models_only:
        return
    index = EvidenceIndex(corpus(FRONTEND), args.directory)
    result = benchmark(index)
    output = FRONTEND / "analyst-retrieval.json"
    output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    if args.xquad:
        result["xquad"] = external(args.directory, index)
    result["peak_rss_mib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (
        1024**2 if sys.platform == "darwin" else 1024
    )
    output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
