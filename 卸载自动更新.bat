@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================================
echo   卸载开机自动更新任务
echo ============================================================
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\uninstall_auto_update.ps1"
echo.
pause
