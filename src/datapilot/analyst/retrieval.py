"""Versioned evidence retrieval. Text is inert and is never executed as an instruction."""

from __future__ import annotations

import hashlib
import json
import math
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np

from ..retrieval_study import OnnxEncoder, hybrid_scores, ranked_indices

RERANKER = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
REVISION = "1427fd652930e4ba29e8149678df786c240d8825"
RERANK_FILES = {
    "tokenizer.json": "62c24cdc13d4c9952d63718d6c9fa4c287974249e16b7ade6d5a85e7bbb75626",
    "onnx/model_qint8_arm64.onnx": "1825907d6c1a9001ff78124780bbde20a614a8c3df3b63409cf3c72c6fe5c8b4",
}
METHODS = ("bm25", "e5", "rrf", "rerank")


def tokens(text: str) -> list[str]:
    normalized = unicodedata.normalize("NFC", text.casefold())
    return "".join(c if c.isalnum() or unicodedata.category(c).startswith("M") else " " for c in normalized).split()


class BM25:
    """BM25 with positive IDF and posting lists. Equal scores retain document order."""

    def __init__(self, texts: list[str]):
        self.count = len(texts)
        self.postings: dict[str, list[tuple[int, float]]] = {}
        documents = [Counter(tokens(t)) for t in texts]
        average = sum(sum(d.values()) for d in documents) / len(documents)
        for i, d in enumerate(documents):
            norm = 1.2 * (0.25 + 0.75 * sum(d.values()) / max(average, 1))
            for word, freq in d.items():
                self.postings.setdefault(word, []).append((i, freq * 2.2 / (freq + norm)))

    def score(self, query: str) -> np.ndarray:
        scores = np.zeros(self.count)
        for word in dict.fromkeys(tokens(query)):
            matches = self.postings.get(word, [])
            idf = math.log((self.count + 1) / (len(matches) + 0.5))
            for i, tf in matches:
                scores[i] += idf * tf
        return scores


class Reranker:
    def __init__(self, path: Path):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        for filename, digest in RERANK_FILES.items():
            if hashlib.sha256((path / filename).read_bytes()).hexdigest() != digest:
                raise ValueError(f"Unexpected reranker asset: {filename}")
        self.tokenizer = Tokenizer.from_file(str(path / "tokenizer.json"))
        self.tokenizer.enable_padding(pad_id=1, pad_token="<pad>")
        self.tokenizer.enable_truncation(max_length=256)
        config = ort.SessionOptions()
        config.intra_op_num_threads = 2
        config.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            str(path / "onnx/model_qint8_arm64.onnx"), config, providers=["CPUExecutionProvider"]
        )
        self.inputs = {item.name for item in self.session.get_inputs()}

    def score(self, query: str, candidates: list[str]) -> np.ndarray:
        encoded = self.tokenizer.encode_batch([(query, p) for p in candidates])
        features = {"input_ids": "ids", "attention_mask": "attention_mask", "token_type_ids": "type_ids"}
        data = {
            key: np.asarray([getattr(row, features[key]) for row in encoded], dtype=np.int64) for key in self.inputs
        }
        return self.session.run(None, data)[0].reshape(-1)


def corpus(frontend: Path) -> list[dict[str, Any]]:
    original = json.loads((frontend / "retrieval-study.json").read_text())["passages"]
    snapshot = json.loads((frontend / "olist-snapshot.json").read_text())
    model = snapshot["browser_models"]["classification"]
    extras = {
        "classification-scope": " ".join(model["limitations"]),
        "delivery-duration": " ".join(snapshot["browser_models"]["regression"]["limitations"]),
        "order-time": " ".join(snapshot["source"]["definitions"].values()),
        "queue-scope": json.loads((frontend / "olist-training-sample.json").read_text())["source"]["scope"],
        "review-study": " ".join(json.loads((frontend / "review-study.json").read_text())["limitations"]),
    }
    sources = {"review-study": "review-study.json", "queue-scope": "olist-training-sample.json"}
    return original + [
        dict(
            id="v2-" + key,
            title=key.replace("-", " ").title(),
            source=sources.get(key, "olist-snapshot.json"),
            text=value,
        )
        for key, value in extras.items()
    ]


def fingerprint(passages: list[dict]) -> str:
    return hashlib.sha256(json.dumps(passages, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


class EvidenceIndex:
    def __init__(
        self,
        passages: list[dict],
        directory: Path | None = None,
        encoder: OnnxEncoder | None = None,
        reranker: Reranker | None = None,
    ):
        self.passages = passages
        self.texts = [p["text"] for p in passages]
        self.lexical = BM25(self.texts)
        self.encoder = encoder or (OnnxEncoder(directory / "e5") if directory else None)
        self.reranker = reranker or (Reranker(directory / "rerank") if directory else None)
        self.vectors = self.encoder.encode(self.texts, "passage") if self.encoder else None

    def rank(self, query: str, method: str, vector: np.ndarray | None = None) -> tuple[list[int], float]:
        lexical = self.lexical.score(query)
        if method == "bm25":
            return ranked_indices(lexical)[:3], float(lexical.max())
        if self.encoder is None or self.vectors is None or method not in METHODS:
            raise ValueError("Unconfigured search method")
        if vector is None:
            vector = self.encoder.encode([query], "query")[0]
        dense = self.vectors @ vector
        scores = dense if method == "e5" else hybrid_scores(lexical, dense)
        order = ranked_indices(scores)
        if method == "rerank":
            if self.reranker is None:
                raise ValueError("Missing reranker")
            logits = self.reranker.score(query, [self.texts[i] for i in order[:10]])
            return [order[i] for i in ranked_indices(logits)[:3]], float(logits.max())
        return order[:3], float(scores.max())

    def explain(self, query: str, method: str, threshold: float) -> dict[str, Any]:
        """Every score and rank behind `rank`, for the ten passages that reach the last stage."""
        lexical = self.lexical.score(query)
        keyword = ranked_indices(lexical)
        stages: dict[str, tuple[list[int], np.ndarray]] = {"keyword": (keyword, lexical)}
        final = keyword
        if method != "bm25":
            if self.encoder is None or self.vectors is None or method not in METHODS:
                raise ValueError("Unconfigured search method")
            dense = self.vectors @ self.encoder.encode([query], "query")[0]
            fused = hybrid_scores(lexical, dense)
            stages["embedding"] = (ranked_indices(dense), dense)
            stages["fused"] = (ranked_indices(fused), fused)
            final = stages["embedding" if method == "e5" else "fused"][0]
        shown = final[:10]
        if method == "rerank":
            if self.reranker is None:
                raise ValueError("Missing reranker")
            logits = self.reranker.score(query, [self.texts[i] for i in shown])
            order = ranked_indices(logits)
            stages["rerank"] = ([shown[i] for i in order], _spread(shown, logits, len(self.texts)))
            shown = stages["rerank"][0]
        last = {"bm25": "keyword", "e5": "embedding", "rrf": "fused", "rerank": "rerank"}[method]
        score = float(max(stages[last][1][i] for i in shown))
        places = {name: {index: place for place, index in enumerate(order, 1)} for name, (order, _) in stages.items()}
        return {
            "method": method,
            "threshold": threshold,
            "score": score,
            "accepted": bool(score >= threshold),
            "stages": list(stages),
            "passages": [
                {
                    **{key: self.passages[i][key] for key in ("id", "title", "source", "text")},
                    "scores": {name: float(scores[i]) for name, (_, scores) in stages.items()},
                    # A passage without a single word of the question has no keyword rank.
                    "ranks": {
                        name: None if name == "keyword" and lexical[i] == 0 else places[name][i] for name in stages
                    },
                }
                for i in shown
            ],
        }


def _spread(positions: list[int], values: np.ndarray, size: int) -> np.ndarray:
    """Scores of some passages at their place among all of them."""
    result = np.full(size, -np.inf)
    result[positions] = values
    return result
