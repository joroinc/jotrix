Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = "D:\Projects\Jotrix"
WshShell.Run """D:\Projects\Jotrix\.venv\Scripts\pythonw.exe"" ""D:\Projects\Jotrix\dashboard\run_silent.py""", 0, False
WScript.Sleep 1800
WshShell.Run "http://127.0.0.1:8088", 1, False
