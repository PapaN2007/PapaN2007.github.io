<#
  auto_sync.ps1: keeps https://papan2007.github.io in sync with your PC.

  1. Pulls the latest commits (the GitHub Action also commits to main).
  2. Runs sync_data.py (new GitHub repos + `portfolio`-tagged Obsidian notes).
  3. If data/projects.json changed, commits and pushes ONLY that file.
  4. Posts newly added Obsidian project notes to Discord (if DISCORD_WEBHOOK_URL is in .env).

  Runs silently from Task Scheduler (task "ObsidianPortfolioSync").
  Log: logs\auto_sync.log (gitignored)

  Manual run:   powershell -ExecutionPolicy Bypass -File .\auto_sync.ps1
  Register task: powershell -ExecutionPolicy Bypass -File .\auto_sync.ps1 -Register
#>
param([switch]$Register)

$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
$TaskName = 'ObsidianPortfolioSync'

# ---------------------------------------------------------------- task registration
if ($Register) {
    $ps = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $psArgs = "-NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$Root\auto_sync.ps1`""
    # conhost --headless runs PowerShell with no window at all (no flash every hour).
    $action = New-ScheduledTaskAction -Execute 'conhost.exe' -Argument "--headless `"$ps`" $psArgs" -WorkingDirectory $Root
    $hourly = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) -RepetitionInterval (New-TimeSpan -Hours 1)
    $logon = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
    $logon.Delay = 'PT2M'   # give OneDrive and the network a moment after logon
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -RunOnlyIfNetworkAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 10)
    $principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger @($hourly, $logon) -Settings $settings `
        -Principal $principal -Description 'Syncs GitHub repos + portfolio-tagged Obsidian notes to papan2007.github.io every hour.' -Force | Out-Null
    Write-Output "Registered scheduled task '$TaskName' (hourly + at logon)."
    exit 0
}

# ---------------------------------------------------------------- logging
$LogDir = Join-Path $Root 'logs'
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$Log = Join-Path $LogDir 'auto_sync.log'
if ((Test-Path $Log) -and (Get-Item $Log).Length -gt 512KB) {   # keep the log small
    Get-Content $Log -Tail 400 | Set-Content $Log -Encoding utf8
}
function Write-Log([string]$msg) {
    $line = '{0}  {1}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $msg
    Add-Content -Path $Log -Value $line -Encoding utf8
    Write-Host $line   # Write-Host, not Write-Output, so it never mixes into function return values
}

# Run a native command, log its output, return its exit code.
function Invoke-Logged([string]$exe, [string[]]$cmdArgs) {
    $out = & $exe @cmdArgs 2>&1 | ForEach-Object { "$_" }
    foreach ($l in $out) { if ($l.Trim()) { Write-Log "    $l" } }
    return $LASTEXITCODE
}

# One run at a time (hourly + logon triggers could overlap).
$mutex = New-Object System.Threading.Mutex($false, 'Global\ObsidianPortfolioSync')
if (-not $mutex.WaitOne(0)) { Write-Log 'Another sync is already running; skipping.'; exit 0 }

$tmpBefore = Join-Path $env:TEMP 'portfolio_projects_before.json'
try {
    Set-Location $Root
    $ErrorActionPreference = 'Continue'   # git/python write progress to stderr; judge by exit codes
    $env:PYTHONIOENCODING = 'utf-8'
    Write-Log '--- sync started'

    $python = (Get-Command python -ErrorAction SilentlyContinue).Source
    if (-not $python) { $python = (Get-Command py -ErrorAction SilentlyContinue).Source }
    if (-not $python) { Write-Log 'ERROR: python not found on PATH.'; exit 1 }
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) { Write-Log 'ERROR: git not found on PATH.'; exit 1 }

    # 1. Pull first so we never push on top of a stale main.
    if ((Invoke-Logged git @('pull', '--rebase', '--autostash', '--quiet', 'origin', 'main')) -ne 0) {
        Invoke-Logged git @('rebase', '--abort') | Out-Null
        Write-Log 'ERROR: git pull failed (offline or conflict). Will retry next hour.'
        exit 1
    }

    # 2. Sync.
    Copy-Item 'data\projects.json' $tmpBefore -Force
    if ((Invoke-Logged $python @('sync_data.py')) -ne 0) { Write-Log 'ERROR: sync_data.py failed.'; exit 1 }

    # 3. Commit + push only data/projects.json.
    & git diff --quiet -- 'data/projects.json'
    if ($LASTEXITCODE -eq 0) { Write-Log 'No changes. Site already up to date.'; exit 0 }

    Invoke-Logged git @('add', '--', 'data/projects.json') | Out-Null
    if ((Invoke-Logged git @('commit', '--quiet', '-m', 'Auto-sync portfolio from PC (GitHub + Obsidian)', '--', 'data/projects.json')) -ne 0) {
        Write-Log 'ERROR: git commit failed.'; exit 1
    }
    if ((Invoke-Logged git @('push', '--quiet', 'origin', 'HEAD:main')) -ne 0) {
        Write-Log 'ERROR: git push failed. The commit is kept locally and will go out next run.'; exit 1
    }
    Write-Log 'Pushed updated data/projects.json. The site redeploys in about a minute.'

    # 4. Discord: announce newly added Obsidian notes (GitHub repo news is posted by the Action).
    $envFile = Join-Path $Root '.env'
    if (Test-Path $envFile) {
        $hook = Get-Content $envFile | Where-Object { $_ -match '^\s*DISCORD_WEBHOOK_URL\s*=' } | Select-Object -Last 1
        if ($hook) {
            $env:DISCORD_WEBHOOK_URL = ($hook -split '=', 2)[1].Trim().Trim('"')
            Invoke-Logged $python @('notify_discord.py', '--notes', $tmpBefore, 'data\projects.json') | Out-Null
            Remove-Item Env:\DISCORD_WEBHOOK_URL -ErrorAction SilentlyContinue
        }
    }
    Write-Log '--- sync finished'
}
finally {
    Remove-Item $tmpBefore -Force -ErrorAction SilentlyContinue
    $mutex.ReleaseMutex() | Out-Null
    $mutex.Dispose()
}
