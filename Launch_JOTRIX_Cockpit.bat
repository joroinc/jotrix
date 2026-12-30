@echo off
title JOTRIX Command Cockpit (Local)
cd /d D:\Projects\Jotrix
echo Starting JOTRIX Command Cockpit on http://127.0.0.1:8088 ...
start "" http://127.0.0.1:8088
D:\Projects\Jotrix\.venv\Scripts\uvicorn.exe dashboard.server:app --host 127.0.0.1 --port 8088
pause
