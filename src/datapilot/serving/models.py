"""Pydantic request and response schemas for the v1 API."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

Category = Annotated[str, Field(max_length=60)]


class OrderIn(BaseModel):
    """Order-time inputs only. Outcomes such as delivery date or review score are never accepted."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "order_value": 120.0,
                "freight_value": 15.5,
                "distance_km": 900.0,
                "promised_days": 4,
                "items_count": 2,
                "category": "home",
            }
        },
    )
    order_value: float | None = Field(None, ge=0, le=1_000_000)
    freight_value: float | None = Field(None, ge=0, le=100_000)
    distance_km: float | None = Field(None, ge=0, le=20_000)
    promised_days: float | None = Field(None, ge=0, le=365)
    items_count: int | None = Field(None, ge=0, le=1_000)
    category: Category | None = None


class Reason(BaseModel):
    feature: str
    contribution: float
    direction: Literal["increases", "decreases"]


class ModelRef(BaseModel):
    name: str
    bundle_version: str
    estimator: str
    synthetic: bool


class LateDeliveryOut(BaseModel):
    request_id: str
    model: ModelRef
    late_probability: float
    risk_band: Literal["low", "medium", "high"]
    reasons: list[Reason]
    note: str = "Probability is an uncalibrated linear-model score."


class DeliveryDaysOut(BaseModel):
    request_id: str
    model: ModelRef
    predicted_days: float
    reasons: list[Reason]


class BatchIn(BaseModel):
    orders: list[OrderIn] = Field(min_length=1)


class BatchRow(BaseModel):
    late_probability: float
    risk_band: Literal["low", "medium", "high"]
    predicted_days: float


class BatchOut(BaseModel):
    request_id: str
    model_version: str
    count: int
    predictions: list[BatchRow]
