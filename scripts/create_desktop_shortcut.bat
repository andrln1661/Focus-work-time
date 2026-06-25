@echo off
powershell -Command "$WshShell = New-Object -ComObject WScript.Shell; $Shortcut = $WshShell.CreateShortcut([System.IO.Path]::Combine([System.Environment]::GetFolderPath('Desktop'), 'Deep Focus Timer.lnk')); $Shortcut.TargetPath = 'C:\Users\Setsinski\miniconda3\envs\focus_timer_env\pythonw.exe'; $Shortcut.Arguments = 'main.py'; $Shortcut.WorkingDirectory = 'f:\Focus work time'; $Shortcut.Save()"
echo Shortcut "Deep Focus Timer" has been created on your Desktop!
pause
