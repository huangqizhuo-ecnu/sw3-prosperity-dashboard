# 注册 Windows 计划任务：开机登录 + 每小时静默检查更新并自动推送 GitHub（无需管理员权限）
$ErrorActionPreference = 'Stop'

$TaskName = 'SW3_Prosperity_AutoUpdate'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$ScriptPath = Join-Path $ProjectRoot 'auto_update.py'

if (-not (Test-Path $ScriptPath)) {
    throw "未找到自动更新脚本: $ScriptPath"
}

$PythonCmd = Get-Command pythonw.exe -ErrorAction SilentlyContinue
if (-not $PythonCmd) {
    $PythonCmd = Get-Command python.exe -ErrorAction Stop
}
$PythonExe = $PythonCmd.Source

Write-Host "项目目录 : $ProjectRoot"
Write-Host "解释器   : $PythonExe"
Write-Host "任务名称 : $TaskName"

$Action = New-ScheduledTaskAction `
    -Execute $PythonExe `
    -Argument "`"$ScriptPath`"" `
    -WorkingDirectory $ProjectRoot

# 触发器 1：当前用户登录 Windows 2 分钟后运行（开机联网自动检查）
$TriggerLogon = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$TriggerLogon.Delay = 'PT2M'

# 触发器 2：每小时自动轮询检查一次（若开机时尚未连网或尚未登录 Wind，稍后会自动补跑）
$StartAt = (Get-Date).Date.AddMinutes(5)
$TriggerHourly = New-ScheduledTaskTrigger `
    -Once `
    -At $StartAt `
    -RepetitionInterval (New-TimeSpan -Hours 1) `
    -RepetitionDuration (New-TimeSpan -Days 3650)

$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -MultipleInstances IgnoreNew `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 20)

$Principal = New-ScheduledTaskPrincipal `
    -UserId "$env:USERDOMAIN\$env:USERNAME" `
    -LogonType Interactive `
    -RunLevel Limited

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger @($TriggerLogon, $TriggerHourly) `
    -Settings $Settings `
    -Principal $Principal `
    -Description '申万三级行业周度景气看板：开机登录及每小时静默检测，联网且 Wind 在线时自动增量更新最新完整周并推送 GitHub Pages。' `
    -Force | Out-Null

Write-Host ''
Write-Host "[完成] 已成功注册计划任务: $TaskName" -ForegroundColor Green
Get-ScheduledTask -TaskName $TaskName | Select-Object TaskName, State | Format-Table -AutoSize
Get-ScheduledTaskInfo -TaskName $TaskName | Select-Object LastRunTime, NextRunTime, LastTaskResult | Format-Table -AutoSize
