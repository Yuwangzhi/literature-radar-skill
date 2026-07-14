param(
  [string]$TaskName = "Literature Radar",
  [string]$Time = "08:00",
  [string]$OutputDir = ".\outputs\literature-radar",
  [string]$ObsidianRoot = "",
  [string[]]$EmailTo = @(),
  [string]$Config = "",
  [string]$Mode = "daily",
  [int]$Days = 1095,
  [int]$Limit = 10,
  [int]$LatestLimit = 7,
  [int]$ClassicLimit = 3,
  [int]$PerTopic = 120,
  [switch]$Download,
  [switch]$Auto,
  [switch]$NoAutoExcludeExisting
)

$ErrorActionPreference = "Stop"

$SkillDir = Split-Path -Parent (Split-Path -Parent $PSCommandPath)
$ScriptPath = Join-Path $SkillDir "scripts\literature_radar.py"
$Python = (Get-Command python).Source

$OutputDir = (New-Item -ItemType Directory -Force -Path $OutputDir).FullName

$ArgsList = @(
  "`"$ScriptPath`"",
  "--mode", "$Mode",
  "--output-dir", "`"$OutputDir`"",
  "--days", "$Days",
  "--limit", "$Limit",
  "--latest-limit", "$LatestLimit",
  "--classic-limit", "$ClassicLimit",
  "--per-topic", "$PerTopic"
)

if ($Config) {
  $ArgsList += @("--config", "`"$Config`"")
}
if (-not $NoAutoExcludeExisting) {
  $ArgsList += "--auto-exclude-existing"
}
if ($ObsidianRoot) {
  $ArgsList += @("--obsidian-root", "`"$ObsidianRoot`"")
}
if ($Download) {
  $ArgsList += "--download"
}
if ($Auto) {
  $ArgsList += "--auto"
}
foreach ($Recipient in $EmailTo) {
  if ($Recipient) {
    $ArgsList += @("--email-to", "`"$Recipient`"")
  }
}

$RunnerPath = Join-Path $OutputDir "run-literature-radar.cmd"
$RunnerBody = @"
@echo off
cd /d "$OutputDir"
"$Python" $($ArgsList -join " ")
"@
Set-Content -Path $RunnerPath -Value $RunnerBody -Encoding ASCII

$Action = New-ScheduledTaskAction -Execute $RunnerPath
$Trigger = New-ScheduledTaskTrigger -Daily -At $Time
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -StartWhenAvailable
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Force | Out-Null

Write-Host "Installed scheduled task: $TaskName"
Write-Host "Runner: $RunnerPath"
Write-Host "Reminder: configure LITRADAR_SMTP_* user environment variables before relying on email delivery."


