"""Windowless launcher for JOTRIX Command Cockpit (safe under pythonw.exe where stdout/stderr are None)."""

from __future__ import annotations

import socket
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

LOG_PATH = Path(__file__).resolve().parent / "cockpit.log"


def _port_in_use(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.4):
            return True
    except OSError:
        return False


def main() -> None:
    if _port_in_use("127.0.0.1", 8088):
        return

    log_file = open(LOG_PATH, "a", encoding="utf-8", buffering=1)
    if sys.stdout is None:
        sys.stdout = log_file
    if sys.stderr is None:
        sys.stderr = log_file

    import uvicorn

    uvicorn.run(
        "dashboard.server:app",
        host="127.0.0.1",
        port=8088,
        log_config=None,
    )


if __name__ == "__main__":
    main()
