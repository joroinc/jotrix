"""Local-only FastAPI server for the JOTRIX Command Cockpit (binds strictly to 127.0.0.1)."""

from __future__ import annotations

import asyncio
import os
import signal
import threading
from datetime import date
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field

from .collector import collect_all_metrics
from .db import (
    add_revenue_entry,
    delete_revenue_entry,
    get_history,
    get_latest_snapshot,
    get_revenue_summary,
    get_settings,
    init_db,
    save_snapshot,
    update_settings,
)

DASHBOARD_DIR = Path(__file__).resolve().parent
REPO_ROOT = DASHBOARD_DIR.parent

app = FastAPI(title="JOTRIX Command Cockpit (Local)", docs_url=None, redoc_url=None)


class SettingsPayload(BaseModel):
    apify_username: str | None = None
    apify_token: str | None = None
    monthly_goal_usd: str | None = None
    milestone1_goal_usd: str | None = None
    target_date: str | None = None
    render_base_url: str | None = None


class RevenuePayload(BaseModel):
    month_key: str = Field(..., pattern=r"^\d{4}-\d{2}$")
    channel: str = Field(..., min_length=2, max_length=40)
    product: str = Field(..., min_length=2, max_length=60)
    amount_usd: float = Field(..., ge=0.0)
    subscribers: int = Field(default=0, ge=0)
    note: str = ""


AUTO_REFRESH_SECONDS = 180
_sync_lock: asyncio.Lock | None = None
_bg_task: asyncio.Task[Any] | None = None


async def _sync_metrics(force_insert: bool = False) -> dict[str, Any]:
    global _sync_lock
    if _sync_lock is None:
        _sync_lock = asyncio.Lock()
    async with _sync_lock:
        settings = get_settings()
        data = await collect_all_metrics(settings)
        save_snapshot(data, force_insert=force_insert)
        return {
            "settings": _mask_settings(settings),
            "latest": get_latest_snapshot(),
            "history": get_history(limit=60),
            "revenue": get_revenue_summary(),
        }


async def _auto_poll_loop() -> None:
    while True:
        try:
            await _sync_metrics(force_insert=False)
        except Exception:
            pass
        await asyncio.sleep(AUTO_REFRESH_SECONDS)


@app.on_event("startup")
async def _startup() -> None:
    global _bg_task
    init_db()
    _bg_task = asyncio.create_task(_auto_poll_loop())


@app.on_event("shutdown")
async def _shutdown() -> None:
    if _bg_task is not None:
        _bg_task.cancel()


@app.get("/", response_class=HTMLResponse)
async def index() -> HTMLResponse:
    html_path = DASHBOARD_DIR / "static" / "index.html"
    return HTMLResponse(html_path.read_text(encoding="utf-8"))


@app.get("/logo.jpg")
async def logo() -> FileResponse:
    logo_path = REPO_ROOT / "jotrix.jpg"
    if not logo_path.exists():
        raise HTTPException(status_code=404, detail="Logo not found")
    return FileResponse(logo_path, media_type="image/jpeg")


@app.get("/favicon.ico")
async def favicon() -> FileResponse:
    fav_path = DASHBOARD_DIR / "static" / "favicon.png"
    if fav_path.exists():
        return FileResponse(fav_path, media_type="image/png")
    logo_path = REPO_ROOT / "jotrix.jpg"
    if not logo_path.exists():
        raise HTTPException(status_code=404, detail="Logo not found")
    return FileResponse(logo_path, media_type="image/jpeg")


@app.post("/api/shutdown")
async def api_shutdown() -> dict[str, str]:
    """Cleanly stop the local background Cockpit server from the browser."""
    def _stop() -> None:
        import time
        time.sleep(0.3)
        os.kill(os.getpid(), signal.SIGTERM)

    threading.Thread(target=_stop, daemon=True).start()
    return {"status": "shutting_down"}


def _mask_settings(raw: dict[str, str]) -> dict[str, Any]:
    token = raw.get("apify_token") or ""
    target_str = raw.get("target_date") or "2027-05-27"
    try:
        target_dt = date.fromisoformat(target_str)
        days_left = max(0, (target_dt - date.today()).days)
    except ValueError:
        days_left = 0

    return {
        "apify_username": raw.get("apify_username") or "jotrix",
        "has_apify_token": bool(token),
        "apify_token_masked": (f"{token[:8]}...{token[-4:]}" if len(token) > 14 else ("***" if token else "")),
        "monthly_goal_usd": float(raw.get("monthly_goal_usd") or 3000),
        "milestone1_goal_usd": float(raw.get("milestone1_goal_usd") or 300),
        "target_date": target_str,
        "days_to_target": days_left,
        "render_base_url": raw.get("render_base_url") or "https://jotrix-api.onrender.com",
    }


@app.get("/api/state")
async def api_state() -> dict[str, Any]:
    settings = get_settings()
    latest = get_latest_snapshot()
    if latest is None:
        latest = await collect_all_metrics(settings)
        save_snapshot(latest)
        latest = get_latest_snapshot()
    return {
        "settings": _mask_settings(settings),
        "latest": latest,
        "history": get_history(limit=60),
        "revenue": get_revenue_summary(),
    }


@app.post("/api/refresh")
async def api_refresh(auto: bool = False) -> dict[str, Any]:
    return await _sync_metrics(force_insert=not auto)


@app.post("/api/settings")
async def api_update_settings(payload: SettingsPayload) -> dict[str, Any]:
    updates = {k: v for k, v in payload.model_dump().items() if v is not None}
    updated = update_settings(updates)
    return {"settings": _mask_settings(updated)}


@app.post("/api/revenue")
async def api_add_revenue(payload: RevenuePayload) -> dict[str, Any]:
    entry_id = add_revenue_entry(
        month_key=payload.month_key,
        channel=payload.channel,
        product=payload.product,
        amount_usd=payload.amount_usd,
        subscribers=payload.subscribers,
        note=payload.note,
    )
    return {"id": entry_id, "revenue": get_revenue_summary()}


@app.delete("/api/revenue/{entry_id}")
async def api_delete_revenue(entry_id: int) -> dict[str, Any]:
    delete_revenue_entry(entry_id)
    return {"revenue": get_revenue_summary()}
