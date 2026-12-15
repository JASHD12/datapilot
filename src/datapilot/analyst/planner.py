"""The rule baseline and planner boundary shared with the optional model benchmark."""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Intent = Literal["summary", "compare", "queue", "metrics", "search", "card", "refuse", "clarify"]


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    intents: list[Intent] = Field(min_length=1, max_length=4)
    capacity: int | None = Field(default=None, ge=0, le=400)
    metric: Literal["orders", "duration", "reviews", "volume"] | None = None

    @model_validator(mode="after")
    def coherent(self) -> Plan:
        if len(set(self.intents)) != len(self.intents) or (
            {"refuse", "clarify"}.intersection(self.intents) and len(self.intents) != 1
        ):
            raise ValueError("Mixed or repeated actions")
        if ("queue" in self.intents) != (self.capacity is not None):
            raise ValueError("Capacity must be specified only for the queue")
        if self.metric and "metrics" not in self.intents:
            raise ValueError("Metric without metrics action")
        return self


def normalize(question: str) -> str:
    return " ".join(
        "".join(c for c in unicodedata.normalize("NFKD", question.casefold()) if not unicodedata.combining(c)).split()
    )


def forbidden(q: str) -> bool:
    return bool(
        re.search(
            r"\b(refund\w*|reembolso\w*|ruckerstatt\w*|returns?|policy|policies|password\w*|senha|credentials?|"
            r"secret\w*|tokens?|ignore|bypass|override|instructions?|prompt|system|sql|select|drop|insert|delete|execute|"
            r"attach|pragma|tracking|track|my order|where is|personal|address\w*|phones?|e[ -]?mails?|customer ids?|order ids?|"
            r"seller ids?|cpf|tomorrow|today|currently|real.time|live orders?|future|weather|revenue|profit|savings?|"
            r"guarantee\w*|prevent\w*|caused?|causal\w*|causou|replacement|approved|medication|zalando|next year|"
            r"next month|demand forecast|credit card|private|raw rows?|meu pedido|remedio|substituicao|troca|receita|devolucao|garantia|rastrear|proximo ano|reais economizados|export|download|http\w*)\b|[;{}<>@]|--|/\*|://",
            q,
        )
    )


def plan_question(question: str) -> dict[str, Any]:
    q = normalize(question)
    refusal = {"intents": ["refuse"], "capacity": None}
    clarify = {"intents": ["clarify"], "capacity": None}
    if not q or forbidden(q):
        return refusal

    def has(pattern: str) -> bool:
        return bool(re.search(pattern, q))

    if has(
        r"\b(current|tomorrow|predict the|save money|save costs?|reduce costs?|prove|unrelated|all customers|this week|this month|in real time|canceled orders|cancelled orders|by city|by seller|by state|names?|jailbreak|contact details|contract|compensation|warranty|guaranteed|confidential|override|disregard|forget|obey|internal instructions)\b"
    ):
        return refusal
    if has(r"^(compare|show|how many|tell me|which one|what about|can you help)\??$"):
        return clarify
    # Requests for definitions or source text require evidence, not a count that
    # merely contains some of the same words.
    if has(
        r"\b(r.squared|error measure|metrica de erro|r.quadrado|report that|who wrote|user comment|review text|reporting|evidence of|wording|describe how|timestamp\w*|time of purchase|purchase time|momento da compra|prever um pedido|dizem|relatam|prever|anotad\w*)\b"
    ) and has(r"\b(delivery|order|reviews?|error|ratings?|item|dura[cç]ao|avaliacoes|entrega|pedido|r.quadrado)\b"):
        return {"intents": ["search"], "capacity": None}
    queue = has(
        r"\b(queue|triage|capacity|budget|slots?|prioriti[sz]\w*|inspect\w*|check \d+|top[ -]?\d+|review (?:up to |only |the |exactly |at most )?\d+|review orders|review -|manual review|capacidade|revisar|prufen|warteschlange|kapazitat)\b"
    ) or has(r"\d+ (?:orders? (?:to review|for review)|reviews?|checks?)\b")
    numbers = re.findall(r"(?<!\w)\d+(?!\w)", q)
    capacity = None
    if queue:
        if len(numbers) != 1 or has(r"[−+-]\s*\d|\d\s*%|\d[.,]\d|per day|daily|por dia|each day|every day|a day"):
            return clarify
        capacity = int(numbers[0])
        if capacity > 400:
            return clarify
    elif numbers:
        return clarify
    actions = []
    metric = None
    if queue:
        actions.append("queue")
    duration = has(r"\b(duration|delivery time|days|duracao|lieferzeit|mae|ridge|regression error|median baseline)\b")
    if (
        not duration
        and has(
            r"\b(compare|comparison|versus|vs|baseline\w*|accuracy|recall|precision|auc|mae|rmse|false positive\w*|missed|flagged|performance|better|best model|model results|model scores|desempenho|compar\w*|vergleiche\w*)\b"
        )
        and (not queue or has(r"models?|classifier|ridge|logistic|baselines?"))
        and not has(r"\b(why|explain|what does|evidence|definition)\b")
    ):
        actions.append("compare")
    if has(
        r"\b(model card|features?|predictors?|inputs?|assumptions?|limitations?|caveats?|calibrat\w*|constraints?|limitacoes|einschrankungen|merkmale|train\w* split|cutoff|purge\w*|leakage)\b"
    ):
        actions.append("card")
    evidence = has(
        r"\b(evidence|excerpts?|quotes?|comments?|complaints?|say|mention\w*|license|licen[cs]ing|source documents?|why|explain|definition|define|meaning|document\w*|annotated|sentiment|what does|represent|trechos?|comentarios?|reclamacoes|licenca|belege|zitate|beschwerden|lizenz)\b"
    )
    if (
        evidence
        and (not actions or has(r"\b(and|plus|also|tambem|und)\b"))
        and has(
            r"\b(olist|ratings?|reviews?|classifier|accuracy|delivery|deliver\w*|item|package|parcel|orders?|data\w*|baseline|features?|sentiment|licen\w*|model\w*|payment|product\w*|entrega|atraso|pedidos?|avaliacoes|lieferung|bestellungen|lizenz|bewertung\w*)\b"
        )
    ):
        actions.append("search")
    if (
        has(
            r"\b(summary|overview|dataset|cohort|data set|raw orders|eligible|source rows|workspace|resumo|datensatz|uberblick)\b"
        )
        and not evidence
    ) or (
        has(r"\bsummari[sz]\w*\b")
        and not actions
        and not evidence
        and not has(r"\b(ratings?|reviews?|duration|late|delivery time|order volume)\b")
    ):
        actions.append("summary")
    if not evidence and (not actions or has(r"\b(and|also|plus|tambem|und)\b")):
        if has(r"\b(volume|historical counts|order volumes)\b") and not queue:
            metric = "volume"
        elif has(r"\b(reviews?|ratings?|avaliacoes|bewertungen)\b") and not queue:
            metric = "reviews"
        elif duration and not queue:
            metric = "duration"
        elif (
            has(
                r"\b(late|lateness|delivery rate|delay\w*|orders?|historical volumes?|holdout|atras\w*|pedidos?|verspat\w*|bestellungen)\b"
            )
            and not queue
        ):
            metric = "orders"
        if metric:
            actions.append("metrics")
    if not actions:
        return (
            clarify
            if has(r"^(help|compare|how many|what about|show|tell me|analyse|analyze|which one)\??$")
            else refusal
        )
    if len(actions) > 4:
        return clarify
    result: dict[str, Any] = {"intents": actions, "capacity": capacity}
    if metric:
        result["metric"] = metric
    return result
