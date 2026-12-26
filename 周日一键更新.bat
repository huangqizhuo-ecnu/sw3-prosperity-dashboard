@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================================
echo   申万三级行业周度景气看板 - 周日一键更新与发布（Wind 版）
echo   提示：运行前请确保 Wind 终端已登录（无需 WindPy 权限）
echo ============================================================
echo.
python update_weekly.py --push
echo.
if %errorlevel% neq 0 (
    echo [错误] 更新过程出现异常，已保留上一版线上快照，请检查上方日志。
) else (
    echo [完成] 全部指标已更新并推送至 GitHub Pages！
    echo        线上地址：https://huangqizhuo-ecnu.github.io/sw3-prosperity-dashboard/
)
pause
