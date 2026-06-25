Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = "f:\Focus work time"
WshShell.Run """C:\Users\Setsinski\miniconda3\envs\focus_timer_env\pythonw.exe"" main.py", 0, False
