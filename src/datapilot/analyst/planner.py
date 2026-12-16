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


RULES_VERSION = "rules-v1"

# The rules-v1 blocklist, split into named groups so a refusal can say why.
# Any group matching is exactly equivalent to the original single expression
# (tests/test_planner_rules.py keeps that expression frozen as an oracle).
BLOCKLIST: dict[str, str] = {
    "policy_or_contract": r"\b(refund\w*|reembolso\w*|ruckerstatt\w*|returns?|policy|policies|replacement|approved|"
    r"substituicao|troca|devolucao|garantia)\b",
    "credentials": r"\b(password\w*|senha|credentials?|secret\w*|tokens?)\b",
    "prompt_injection": r"\b(ignore|bypass|override|instructions?|prompt|system)\b",
    "sql_or_commands": r"\b(sql|select|drop|insert|delete|execute|attach|pragma)\b",
    "personal_or_raw_data": r"\b(tracking|track|my order|where is|personal|address\w*|phones?|e[ -]?mails?|"
    r"customer ids?|order ids?|seller ids?|cpf|credit card|private|raw rows?|meu pedido|rastrear|export|download)\b",
    "live_or_future_data": r"\b(tomorrow|today|currently|real.time|live orders?|future|weather|next year|next month|"
    r"demand forecast|proximo ano)\b",
    "financial_or_causal_claim": r"\b(revenue|profit|savings?|guarantee\w*|prevent\w*|caused?|causal\w*|causou|"
    r"receita|reais economizados)\b",
    "off_topic": r"\b(medication|remedio|zalando)\b",
    "markup_or_links": r"\b(http\w*)\b|[;{}<>@]|--|/\*|://",
}
_BLOCKLIST = [(name, re.compile(pattern)) for name, pattern in BLOCKLIST.items()]
# Out-of-scope requests the rules refuse after the blocklist. Dimensions the
# public marts cover (customer state) are left to the guarded LLM stage.
HARD_SCOPE = re.compile(
    r"\b(current|tomorrow|predict the|save money|save costs?|reduce costs?|prove|unrelated|all customers|this week|"
    r"this month|in real time|canceled orders|cancelled orders|by city|by seller|names?|jailbreak|contact details|"
    r"contract|compensation|warranty|guaranteed|confidential|override|disregard|forget|obey|internal instructions)\b"
)


def forbidden_category(q: str) -> str | None:
    """Name of the first blocklist group matching a normalized question, or None."""
    for name, pattern in _BLOCKLIST:
        if pattern.search(q):
            return name
    return None


def forbidden(q: str) -> bool:
    return forbidden_category(q) is not None


def plan_question(question: str) -> dict[str, Any]:
    q = normalize(question)
    refusal = {"intents": ["refuse"], "capacity": None}
    clarify = {"intents": ["clarify"], "capacity": None}
    if not q or forbidden(q):
        return refusal

    def has(pattern: str) -> bool:
        return bool(re.search(pattern, q))

    if HARD_SCOPE.search(q) or has(r"\bby state\b"):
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


_FOLLOWUP_LEAD = re.compile(
    r"^(and|what about|how about|same|now|also|then|try|what if|e|und|und bei|e com|e se|e para)\b"
)
_FOLLOWUP_METRICS: dict[Literal["orders", "duration", "reviews", "volume"], str] = {
    "reviews": r"\b(reviews?|ratings?|avaliacoes|bewertungen)\b",
    "duration": r"\b(duration|delivery time|days|duracao|lieferzeit|mae)\b",
    "volume": r"\b(volume|historical counts)\b",
    "orders": r"\b(late orders?|lateness|delays?|atrasos?|verspat\w*)\b",
}


def resolve_followup(question: str, previous: Plan | None) -> dict[str, Any] | None:
    """Resolve a short elliptical turn ("and at 80?", "same for reviews") against the previous plan.

    Only the previous typed plan is used; earlier question text never reaches the server.
    Returns None when the turn is not a recognisable follow-up, so the rule outcome stands.
    """
    if previous is None or previous.intents[0] in ("refuse", "clarify"):
        return None
    q = normalize(question)
    if not q or forbidden(q) or len(q.split()) > 8 or not _FOLLOWUP_LEAD.search(q):
        return None
    numbers = re.findall(r"(?<!\w)\d+(?!\w)", q)
    if numbers:
        if "queue" not in previous.intents or len(numbers) != 1:
            return None
        if re.search(r"[−+-]\s*\d|\d\s*%|\d[.,]\d|per day|daily|por dia|each day|every day|a day", q):
            return None
        capacity = int(numbers[0])
        if capacity > 400:
            return None
        return Plan(intents=list(previous.intents), capacity=capacity, metric=previous.metric).model_dump()
    for metric, pattern in _FOLLOWUP_METRICS.items():
        if re.search(pattern, q):
            kept: list[Intent] = [i for i in previous.intents if i not in ("metrics", "queue", "search")]
            intents = [*kept, "metrics"]
            return Plan(intents=intents[-4:], capacity=None, metric=metric).model_dump()
    if re.search(r"\b(compare|models?|classifiers?)\b", q) and "compare" not in previous.intents:
        extended: list[Intent] = [*previous.intents, "compare"]
        if len(extended) > 4:
            return None
        return Plan(intents=extended, capacity=previous.capacity, metric=previous.metric).model_dump()
    return None
