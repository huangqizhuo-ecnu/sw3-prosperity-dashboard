@echo off
chcp 65001 >nul
cd /d "%~dp0"
python auto_update.py --status
echo.
powershell -NoProfile -Command "Get-ScheduledTask -TaskName 'SW3_Prosperity_AutoUpdate' -ErrorAction SilentlyContinue | Select-Object TaskName, State | Format-Table -AutoSize; Get-ScheduledTaskInfo -TaskName 'SW3_Prosperity_AutoUpdate' -ErrorAction SilentlyContinue | Select-Object LastRunTime, NextRunTime, LastTaskResult | Format-Table -AutoSize"
pause
