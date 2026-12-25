@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================================
echo   申万三级行业周度景气看板 - 周日一键更新与发布工具
echo ============================================================
echo.
python update_weekly.py --mode ifindpy --push
echo.
if %errorlevel% neq 0 (
    echo [错误] 更新过程出现异常，已保留上一版快照，请检查上方日志。
) else (
    echo [完成] 本周数据已成功更新并推送！
)
pause
