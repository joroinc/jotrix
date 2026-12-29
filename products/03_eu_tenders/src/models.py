"""Pydantic data models for JOTRIX EU Public Tenders & Contract Award Signals."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field

PortalSource = Literal["EU_TED", "UK_FTS", "FR_BOAMP", "CH_SIMAP"]
NoticeKind = Literal["OPEN_TENDER", "CONTRACT_AWARD", "PRIOR_INFO", "OTHER"]
NoticeFilterMode = Literal["all", "open_tenders", "award_signals"]


class TenderNotice(BaseModel):
    # Identity & source
    source: PortalSource
    notice_id: str
    notice_kind: NoticeKind = "OPEN_TENDER"
    country_code: str | None = None
    title: str
    buyer_name: str | None = None
    publication_date: str | None = None
    deadline_date: str | None = None
    days_until_deadline: int | None = None

    # Commercial & classification metadata
    estimated_value: float | None = None
    awarded_value: float | None = None
    currency: str | None = None
    cpv_codes: list[str] = Field(default_factory=list)
    sector: str | None = None

    # B2B Award Signal fields (who just won fresh public budget!)
    winner_names: list[str] = Field(default_factory=list)
    has_award_signal: bool = False

    # Links & summary
    notice_url: str | None = None
    summary: str = ""
    retrieved_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class TenderSearchResponse(BaseModel):
    query: str | None = None
    notice_mode: NoticeFilterMode = "all"
    sources_queried: list[PortalSource] = Field(default_factory=list)
    total_returned: int = 0
    duration_ms: int = 0
    source_counts: dict[str, int] = Field(default_factory=dict)
    notices: list[TenderNotice] = Field(default_factory=list)
