@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================================
echo   安装开机自动更新任务（无需周日手动运行，零弹窗静默执行）
echo ============================================================
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\install_auto_update.ps1"
echo.
pause
