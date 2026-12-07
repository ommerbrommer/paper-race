# Sends paper scores to the phone app: at sign-in and every hour. Reads the paper databases only.
#   .\install-task.ps1            install
#   .\install-task.ps1 -Remove    remove
param([switch]$Remove)
$ErrorActionPreference = 'Stop'
$taskName = 'lt-crypto Phone App'
$python = (Resolve-Path (Join-Path $PSScriptRoot '..\lt-crypto\.venv\Scripts\python.exe')).Path
$log = Join-Path $PSScriptRoot 'export.log'
if (Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue) { Unregister-ScheduledTask -TaskName $taskName -Confirm:$false }
if ($Remove) { Write-Host "Removed: $taskName"; return }
$identity = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$principal = New-ScheduledTaskPrincipal -UserId $identity -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 5) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$command = "& '$python' -u '$PSScriptRoot\export.py' --push 2>&1 | Out-File -Append -Encoding utf8 -LiteralPath '$log'"
$action = New-ScheduledTaskAction -Execute 'conhost.exe' -Argument "--headless powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -Command `"$command`"" -WorkingDirectory $PSScriptRoot
$hourly = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) -RepetitionInterval (New-TimeSpan -Hours 1)
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger @((New-ScheduledTaskTrigger -AtLogOn -User $identity), $hourly) -Principal $principal -Settings $settings -Description 'Sends paper scores to the phone app (reads only).' | Out-Null
Start-ScheduledTask -TaskName $taskName
Start-Sleep -Seconds 20
Get-Content -LiteralPath $log -Tail 3
