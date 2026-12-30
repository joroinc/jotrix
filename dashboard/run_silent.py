"""Windowless, self-opening launcher for JOTRIX Command Cockpit (safe under pythonw.exe)."""

from __future__ import annotations

import socket
import sys
import threading
import time
import traceback
import webbrowser
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

HOST = "127.0.0.1"
PORT = 8088
URL = f"http://{HOST}:{PORT}"
LOG_PATH = Path(__file__).resolve().parent / "cockpit.log"


def _port_open(host: str, port: int, timeout: float = 0.35) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _open_when_ready() -> None:
    for _ in range(40):
        if _port_open(HOST, PORT):
            webbrowser.open(URL)
            return
        time.sleep(0.2)


def main() -> None:
    no_browser = "--no-open" in sys.argv

    # If already running, just open the browser tab and exit cleanly
    if _port_open(HOST, PORT):
        if not no_browser:
            webbrowser.open(URL)
        return

    log_file = open(LOG_PATH, "a", encoding="utf-8", buffering=1)
    if sys.stdout is None:
        sys.stdout = log_file
    if sys.stderr is None:
        sys.stderr = log_file

    if not no_browser:
        threading.Thread(target=_open_when_ready, daemon=True).start()

    try:
        import uvicorn

        uvicorn.run(
            "dashboard.server:app",
            host=HOST,
            port=PORT,
            log_config=None,
        )
    except Exception:
        log_file.write(traceback.format_exc() + "\n")
        log_file.flush()
        raise


if __name__ == "__main__":
    main()
