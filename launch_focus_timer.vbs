Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = "f:\Focus work time"
WshShell.Run """C:\Users\Setsinski\miniconda3\envs\hwi\pythonw.exe"" focus_timer.py", 0, False
