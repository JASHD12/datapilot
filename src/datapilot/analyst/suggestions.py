"""Supported questions that are close to one the rules stopped.

The phrasings were written from the tool definitions, not from the golden set, and each one maps to
its tool through `plan_question` (tests/test_suggestions.py). A suggestion never runs by itself: the
visitor has to click it. scripts/evaluate_suggestions.py tuned the threshold and scored the result.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ..retrieval_study import OnnxEncoder, ranked_indices
from .planner import normalize
from .retrieval import BM25

# Tool, metric and the phrasings that reach it.
PHRASINGS: dict[tuple[str, str | None], tuple[str, ...]] = {
    ("queue", None): (
        "How many late orders do we find if we review 40 orders?",
        "What happens with a review capacity of 20 orders?",
        "Which queue finds more late orders in 80 reviews?",
        "Inspect 100 orders and count the late deliveries",
        "Prioritize 60 orders for manual review",
        "Compare the triage lists for a budget of 120 orders",
        "Quantos atrasos encontramos ao revisar 40 pedidos?",
        "Wie viele Verspätungen bei einer Kapazität von 40 Bestellungen?",
    ),
    ("compare", None): (
        "Compare the delivery models.",
        "Is the logistic classifier better than the baseline?",
        "Which model has the best recall?",
        "Show precision and recall for each classifier",
        "How many orders did the logistic model flag as false positives?",
        "What is the ROC AUC and accuracy of the models?",
        "Compare o desempenho dos modelos",
        "Vergleiche die Modelle",
    ),
    ("metrics", "orders"): (
        "How many orders were delivered late?",
        "What share of orders arrived with a delay?",
        "Count the late and on-time orders",
        "What is the late delivery rate?",
        "How often did orders miss the promised date and arrive late?",
        "Quantos pedidos foram entregues com atraso?",
        "Wie viele Bestellungen kamen verspätet an?",
    ),
    ("metrics", "duration"): (
        "What is the delivery duration error?",
        "How many days is the duration estimate wrong on average?",
        "What is the error of the ridge model for delivery time?",
        "How well can we estimate the delivery time in days?",
        "How long does a delivery take, in days?",
        "Qual é o erro da duração da entrega?",
        "Wie groß ist der Fehler bei der Lieferzeit?",
    ),
    ("metrics", "reviews"): (
        "How many reviews are in each rating group?",
        "How many positive, neutral and negative reviews are there?",
        "Show the distribution of customer ratings",
        "Count the reviews by rating",
        "Quantas avaliações há em cada grupo?",
        "Wie viele Bewertungen gibt es je Gruppe?",
    ),
    ("metrics", "volume"): (
        "What was the order volume over the year?",
        "Show the historical counts of orders",
        "What is the total volume of orders in the period?",
        "Show the volume of orders by day",
        "How large was the daily order volume?",
    ),
    ("summary", None): (
        "Summarize the dataset",
        "Give an overview of the workspace",
        "How many rows are in the cohort?",
        "Which data set is this and how large is it?",
        "How big is the dataset?",
        "Mostre um resumo dos dados",
        "Gib einen Überblick über den Datensatz",
    ),
    ("card", None): (
        "What are the limitations of the model?",
        "Which features does the model use?",
        "Show the model card",
        "Which inputs go into the prediction?",
        "Is the score calibrated?",
        "How do you avoid leakage from after the cutoff?",
        "Quais são as limitações do modelo?",
        "Welche Merkmale nutzt das Modell?",
    ),
    ("search", None): (
        "What do customers say about delivery in their reviews?",
        "Show evidence about a wrong item in an order",
        "Which license does the data use?",
        "Why can accuracy be misleading for late orders?",
        "Explain what a late delivery means in this data",
        "Quote complaints about a damaged product",
    ),
}
ENTRIES = [(question, tool) for tool, questions in PHRASINGS.items() for question in questions]
LIMIT = 3


class Suggester:
    """Rank the phrasings against a question with the pinned E5 encoder, or with BM25 without models."""

    def __init__(self, encoder: OnnxEncoder | None, thresholds: dict[str, float | None]):
        self.encoder = encoder
        self.method = "e5" if encoder else "bm25"
        self.threshold = thresholds.get(self.method)
        texts = [normalize(question) for question, _ in ENTRIES]
        self.lexical = BM25(texts)
        # Both sides are questions, so both take E5's query prefix.
        self.vectors = encoder.encode([question for question, _ in ENTRIES], "query") if encoder else None

    def ranked(self, question: str) -> list[tuple[float, str, tuple[str, str | None]]]:
        """The best phrasing of each tool, closest first."""
        if self.encoder is not None and self.vectors is not None:
            scores = self.vectors @ self.encoder.encode([question], "query")[0]
        else:
            scores = self.lexical.score(normalize(question))
        best: dict[tuple[str, str | None], tuple[float, str]] = {}
        for index in ranked_indices(np.asarray(scores)):
            text, tool = ENTRIES[index]
            best.setdefault(tool, (float(scores[index]), text))
        return [(score, text, tool) for tool, (score, text) in best.items()]

    def suggest(self, question: str) -> list[dict[str, Any]]:
        threshold = self.threshold
        if threshold is None:
            return []
        close = [item for item in self.ranked(question)[:LIMIT] if item[0] >= threshold]
        return [{"question": text, "tool": tool[0]} for _, text, tool in close]


def may_suggest(result: dict) -> bool:
    """Only after the rules found no plan. A blocklisted request gets no help with its wording."""
    return result.get("status") in ("refused", "clarify") and (result.get("decision") or {}).get("stage") != "blocklist"
