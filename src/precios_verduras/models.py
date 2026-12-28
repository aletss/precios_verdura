from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class Observation(BaseModel):
    model_config = ConfigDict(extra="ignore")

    source: str
    date: date
    product_raw: str
    product_canon: str
    variety_quality: str | None = None
    presentation_raw: str | None = None
    unit_norm: str | None = None
    kg_per_unit: float | None = None
    origin_state: str | None = None
    market: str | None = None
    price_min_mxn: float | None = None
    price_max_mxn: float | None = None
    price_freq_mxn: float | None = None
    price_min_per_kg_mxn: float | None = None
    price_max_per_kg_mxn: float | None = None
    price_freq_per_kg_mxn: float | None = None
    price_per_kg_mxn: float | None = None  # referencia principal (frecuente por kg)
    currency: str = "MXN"
    notes: str | None = None
    source_url: str | None = None
    collected_at: datetime = Field(default_factory=datetime.utcnow)
    raw: dict[str, Any] | None = None

    def natural_key(self) -> tuple[str, str, str, str, str, str, str]:
        return (
            self.source,
            self.date.isoformat(),
            self.product_canon.strip().lower(),
            (self.variety_quality or "").strip().lower(),
            (self.presentation_raw or "").strip().lower(),
            (self.origin_state or "").strip().lower(),
            (self.market or "").strip().lower(),
        )
