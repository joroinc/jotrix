"""Local SQLite persistence for JOTRIX Command Cockpit (stays 100% private on your PC)."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DASHBOARD_DIR = Path(__file__).resolve().parent
DB_PATH = DASHBOARD_DIR / "metrics.db"


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                captured_at TEXT NOT NULL,
                render_ok INTEGER NOT NULL DEFAULT 0,
                render_latency_ms INTEGER NOT NULL DEFAULT 0,
                mcp_tools_count INTEGER NOT NULL DEFAULT 0,
                total_users INTEGER NOT NULL DEFAULT 0,
                total_mau INTEGER NOT NULL DEFAULT 0,
                total_bookmarks INTEGER NOT NULL DEFAULT 0,
                total_runs INTEGER NOT NULL DEFAULT 0,
                apify_revenue_usd REAL NOT NULL DEFAULT 0.0,
                payload_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS revenue_entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                recorded_at TEXT NOT NULL,
                month_key TEXT NOT NULL,
                channel TEXT NOT NULL,
                product TEXT NOT NULL,
                amount_usd REAL NOT NULL,
                subscribers INTEGER NOT NULL DEFAULT 0,
                note TEXT DEFAULT ''
            );
            """
        )
        defaults = {
            "apify_username": "jotrix",
            "apify_token": "",
            "monthly_goal_usd": "3000",
            "milestone1_goal_usd": "300",
            "target_date": "2027-05-27",
            "render_base_url": "https://jotrix-api.onrender.com",
        }
        for k, v in defaults.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v)
            )


def get_settings() -> dict[str, str]:
    init_db()
    with _connect() as conn:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
        return {r["key"]: r["value"] for r in rows}


def update_settings(updates: dict[str, str]) -> dict[str, str]:
    init_db()
    with _connect() as conn:
        for k, v in updates.items():
            conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (k, str(v)),
            )
    return get_settings()


def save_snapshot(data: dict[str, Any], force_insert: bool = True) -> int:
    init_db()
    now_dt = datetime.now(timezone.utc)
    now = now_dt.isoformat()
    totals = data.get("totals") or {}
    gateway = data.get("gateway") or {}

    render_ok = 1 if gateway.get("ok") else 0
    render_latency_ms = int(gateway.get("latency_ms") or 0)
    mcp_tools_count = int(gateway.get("mcp_tools_count") or 0)
    total_users = int(totals.get("total_users") or 0)
    total_mau = int(totals.get("monthly_active_users") or 0)
    total_bookmarks = int(totals.get("bookmarks") or 0)
    total_runs = int(totals.get("total_runs") or 0)
    apify_revenue_usd = float(totals.get("apify_revenue_usd") or 0.0)
    payload_str = json.dumps(data, ensure_ascii=False)

    with _connect() as conn:
        if not force_insert:
            prev = conn.execute(
                """
                SELECT id, captured_at, render_ok, total_users, total_mau,
                       total_bookmarks, total_runs
                FROM snapshots
                ORDER BY id DESC
                LIMIT 1
                """
            ).fetchone()
            if prev is not None:
                same_metrics = (
                    prev["render_ok"] == render_ok
                    and prev["total_users"] == total_users
                    and prev["total_mau"] == total_mau
                    and prev["total_bookmarks"] == total_bookmarks
                    and prev["total_runs"] == total_runs
                )
                try:
                    prev_dt = datetime.fromisoformat(prev["captured_at"])
                    age_sec = (now_dt - prev_dt).total_seconds()
                except ValueError:
                    age_sec = 999999
                if same_metrics and age_sec < 1800:
                    conn.execute(
                        """
                        UPDATE snapshots
                        SET captured_at = ?, render_latency_ms = ?, mcp_tools_count = ?, payload_json = ?
                        WHERE id = ?
                        """,
                        (now, render_latency_ms, mcp_tools_count, payload_str, prev["id"]),
                    )
                    return int(prev["id"])

        cur = conn.execute(
            """
            INSERT INTO snapshots (
                captured_at, render_ok, render_latency_ms, mcp_tools_count,
                total_users, total_mau, total_bookmarks, total_runs,
                apify_revenue_usd, payload_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                now,
                render_ok,
                render_latency_ms,
                mcp_tools_count,
                total_users,
                total_mau,
                total_bookmarks,
                total_runs,
                apify_revenue_usd,
                payload_str,
            ),
        )
        return int(cur.lastrowid or 0)


def get_latest_snapshot() -> dict[str, Any] | None:
    init_db()
    with _connect() as conn:
        row = conn.execute(
            "SELECT captured_at, payload_json FROM snapshots ORDER BY id DESC LIMIT 1"
        ).fetchone()
        if not row:
            return None
        payload = json.loads(row["payload_json"])
        payload["captured_at"] = row["captured_at"]
        return payload


def get_history(limit: int = 60) -> list[dict[str, Any]]:
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT captured_at, render_ok, render_latency_ms, total_users,
                   total_mau, total_bookmarks, total_runs, apify_revenue_usd
            FROM snapshots
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(r) for r in reversed(rows)]


def add_revenue_entry(
    month_key: str,
    channel: str,
    product: str,
    amount_usd: float,
    subscribers: int = 0,
    note: str = "",
) -> int:
    init_db()
    now = datetime.now(timezone.utc).isoformat()
    with _connect() as conn:
        cur = conn.execute(
            """
            INSERT INTO revenue_entries (recorded_at, month_key, channel, product, amount_usd, subscribers, note)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (now, month_key, channel, product, float(amount_usd), int(subscribers), note.strip()),
        )
        return int(cur.lastrowid or 0)


def delete_revenue_entry(entry_id: int) -> None:
    init_db()
    with _connect() as conn:
        conn.execute("DELETE FROM revenue_entries WHERE id = ?", (entry_id,))


def get_revenue_summary() -> dict[str, Any]:
    init_db()
    current_month = datetime.now(timezone.utc).strftime("%Y-%m")
    with _connect() as conn:
        entries = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM revenue_entries ORDER BY id DESC LIMIT 100"
            ).fetchall()
        ]
        by_month = [
            dict(r)
            for r in conn.execute(
                """
                SELECT month_key, SUM(amount_usd) as total_usd, SUM(subscribers) as total_subs
                FROM revenue_entries
                GROUP BY month_key
                ORDER BY month_key ASC
                """
            ).fetchall()
        ]

    this_month_usd = sum(e["amount_usd"] for e in entries if e["month_key"] == current_month)
    all_time_usd = sum(e["amount_usd"] for e in entries)
    active_subs = sum(e["subscribers"] for e in entries if e["month_key"] == current_month)

    return {
        "current_month": current_month,
        "this_month_manual_usd": round(this_month_usd, 2),
        "all_time_manual_usd": round(all_time_usd, 2),
        "current_month_subscribers": active_subs,
        "by_month": by_month,
        "entries": entries,
    }
