# Windows Görev Zamanlayıcı'ya günlük çalışmaları ekler.
# Kullanım (PowerShell):  .\install_tasks.ps1                       -> 09:30, 14:30, 20:00
#                         .\install_tasks.ps1 -Times "10:00","18:00"
#                         .\install_tasks.ps1 -LongDays "Monday","Wednesday","Saturday" -LongTime "18:00"
#                           -> sadece haftalık uzun video görevlerini ekler (Shorts görevlerini değiştirmez)
# Kaldırmak için:         Get-ScheduledTask YouTubeShorts_*,YouTubeLong_* | Unregister-ScheduledTask -Confirm:$false
param(
    [string[]]$Times = @("09:30", "14:30", "20:00"),
    [string[]]$LongDays = @(),
    [string]$LongTime = "18:00"
)

$bat = Join-Path $PSScriptRoot "run.bat"
$action = New-ScheduledTaskAction -Execute $bat -WorkingDirectory $PSScriptRoot
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 1) -MultipleInstances IgnoreNew

$folder = (Split-Path $PSScriptRoot -Leaf) -replace "[^A-Za-z0-9]", ""
# Sadece -LongDays verildiyse Shorts görevlerine dokunma
if ($LongDays.Count -eq 0 -or $PSBoundParameters.ContainsKey("Times")) {
    foreach ($t in $Times) {
        $name = "YouTubeShorts_" + $folder + "_" + $t.Replace(":", "")
        $trigger = New-ScheduledTaskTrigger -Daily -At $t
        Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
        Write-Host "Eklendi: $name ($t)"
    }
}
if ($LongDays.Count -gt 0) {
    $batLong = Join-Path $PSScriptRoot "run_long.bat"
    $actionLong = New-ScheduledTaskAction -Execute $batLong -WorkingDirectory $PSScriptRoot
    $settingsLong = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries `
        -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 3) -MultipleInstances IgnoreNew
    $nameLong = "YouTubeLong_" + $folder
    $triggerLong = New-ScheduledTaskTrigger -Weekly -DaysOfWeek $LongDays -At $LongTime
    Register-ScheduledTask -TaskName $nameLong -Action $actionLong -Trigger $triggerLong -Settings $settingsLong -Force | Out-Null
    Write-Host "Eklendi: $nameLong ($($LongDays -join ', ') $LongTime)"
}
Write-Host "Tamam. Log dosyası: $PSScriptRoot\logs\run.log"
