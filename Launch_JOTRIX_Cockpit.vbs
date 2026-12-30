Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = "D:\Projects\Jotrix"
' Launch uvicorn silently with zero black command prompt window (0 = hidden)
WshShell.Run """D:\Projects\Jotrix\.venv\Scripts\pythonw.exe"" -m uvicorn dashboard.server:app --host 127.0.0.1 --port 8088", 0, False
WScript.Sleep 1500
WshShell.Run "http://127.0.0.1:8088", 1, False
