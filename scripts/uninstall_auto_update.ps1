# 卸载 Windows 计划任务：SW3_Prosperity_AutoUpdate
$ErrorActionPreference = 'Stop'
$TaskName = 'SW3_Prosperity_AutoUpdate'

$task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($null -eq $task) {
    Write-Host "[提示] 计划任务 $TaskName 当前不存在，无需卸载。" -ForegroundColor Yellow
} else {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "[完成] 已卸载计划任务: $TaskName" -ForegroundColor Green
}
