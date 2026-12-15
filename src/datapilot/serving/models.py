"""Pydantic request and response schemas for the v1 API."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

Category = Annotated[str, Field(max_length=60)]


class OrderIn(BaseModel):
    """Olist requires exactly order_value, freight_value, promised_days and items_count.

    Only explicit legacy or synthetic bundles accept distance_km and category.
    Outcomes such as delivery date or review score are never accepted.
    """

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "order_value": 120.0,
                "freight_value": 15.5,
                "promised_days": 4,
                "items_count": 2,
            }
        },
    )
    order_value: float | None = Field(None, ge=0, le=1_000_000)
    freight_value: float | None = Field(None, ge=0, le=100_000)
    distance_km: float | None = Field(None, ge=0, le=20_000)
    promised_days: float | None = Field(None, ge=0, le=365)
    items_count: int | None = Field(None, ge=1, le=1_000)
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
    data_source: str
    artifact_sha256: str | None = None


class LateDeliveryOut(BaseModel):
    request_id: str
    model: ModelRef
    late_probability: float
    risk_band: Literal["low", "medium", "high"]
    reasons: list[Reason]
    note: str = "late_probability is an uncalibrated score. Risk bands are illustrative."
    warnings: list[str] = Field(default_factory=list)


class DeliveryDaysOut(BaseModel):
    request_id: str
    model: ModelRef
    predicted_days: float
    reasons: list[Reason]
    warnings: list[str] = Field(default_factory=list)


class BatchIn(BaseModel):
    orders: list[OrderIn] = Field(min_length=1)


class BatchRow(BaseModel):
    late_probability: float
    risk_band: Literal["low", "medium", "high"]
    predicted_days: float
    warnings: list[str] = Field(default_factory=list)


class BatchOut(BaseModel):
    request_id: str
    model_version: str
    synthetic: bool
    models: dict[str, ModelRef]
    note: str = "late_probability is an uncalibrated score. Risk bands are illustrative."
    count: int
    predictions: list[BatchRow]
