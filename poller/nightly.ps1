# Windows version of nightly.sh (for a PC that stays on). Schedule it with Task Scheduler at 02:30.
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
git pull --rebase --autostash -q
python collect/bus_traversals.py
git add data/bus data/bluetooth data/waze data/nextbike data/poller
git diff --cached --quiet
if ($LASTEXITCODE -ne 0) { git commit -q -m "data: live poller $(Get-Date -Format yyyy-MM-dd)"; git push -q }
