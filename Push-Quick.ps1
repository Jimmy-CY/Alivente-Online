<#
.SYNOPSIS
    The quick push: check, commit, push, wait for Live. No suites.

.DESCRIPTION
    8 Dec 2026 - the new way of working. Demetri: "We discuss and design and
    build. No gates. You send me the Push command. I Push (again, no gates)
    and deploy this to Live. You then give me a list of items that must be
    tested. I test and verify."

    What it still checks, because each takes seconds and any one of them
    failing would take the whole site down on deploy:
        1. python manage.py check              - the code loads
        2. python manage.py makemigrations --check
                                                - no database change is missing
        3. python manage.py migrate --check    - your local database is
                                                  up to date (a warning only:
                                                  Live migrates itself)
    Then it commits, pushes, and asks the live site which commit it is
    running until it answers with this one.

    The full suite is still in the repo as a tool (python alv_run.py), and
    Push-PendingChanges.ps1 still runs it. Neither is part of a normal push.

.PARAMETER Message
    The commit subject. Required - there is no default on purpose.
.PARAMETER Body
    Optional paragraphs for the commit body.
.PARAMETER Checks
    What to test on Live, printed at the end.
.PARAMETER Force
    Push even if a check fails. Only when you know why it failed.
.PARAMETER NoWait
    Do not wait for the deploy.

.EXAMPLE
    .\Push-Quick.ps1 -Message "RA53 - FATCA: read the workbook"
#>
[CmdletBinding()]
param(
    [string]$Message,
    [string[]]$Body = @(),
    [string[]]$Checks = @(),
    [switch]$Force,
    [string]$Site = 'https://alivente.online',
    [int]$WaitMinutes = 8,
    [switch]$NoWait
)

$ErrorActionPreference = 'Continue'
$env:PYTHONIOENCODING = ':replace'

function Say  ($t) { Write-Host $t }
function Head ($t) { Write-Host ''; Write-Host $t -ForegroundColor Cyan
                     Write-Host ('-' * $t.Length) -ForegroundColor Cyan }
function Good ($t) { Write-Host ('  OK    ' + $t) -ForegroundColor Green }
function Bad  ($t) { Write-Host ('  FAIL  ' + $t) -ForegroundColor Red }
function Warn ($t) { Write-Host ('  WARN  ' + $t) -ForegroundColor Yellow }

if (-not $Message) {
    Bad 'No commit subject. Pass one:'
    Say '     .\Push-Quick.ps1 -Message "what changed"'
    exit 1
}

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

# ------------------------------------------------------------ repository
Head 'Repository'
& git rev-parse --is-inside-work-tree > $null 2>&1
if ($LASTEXITCODE -ne 0) { Bad "$root is not a git working tree"; exit 1 }
$branch = ([string](& git rev-parse --abbrev-ref HEAD)).Trim()
$origin = (& git remote get-url origin 2>$null)
Say ('  branch  : ' + $branch)
Say ('  origin  : ' + $(if ($origin) { $origin } else { '(none)' }))
if (-not $origin) { Bad 'no origin remote - cannot push'; exit 1 }

$status = & git status --porcelain
if (-not $status) { Say '  (nothing changed - nothing to push)'; exit 0 }
Head 'What will be committed'
$status | ForEach-Object { Say ('  ' + $_) }

# ---------------------------------------------------------------- checks
$failed = 0

Head 'Django check'
$out = & python manage.py check 2>&1
$code = $LASTEXITCODE
$out | ForEach-Object { Say ('  ' + $_) }
if ($code -ne 0) { Bad 'manage.py check failed - the site would not start'; $failed++ }
else { Good 'the code loads' }

Head 'Is a migration missing?'
$out = & python manage.py makemigrations --check --dry-run 2>&1
$code = $LASTEXITCODE
$text = ($out | Out-String)
if ($code -eq 0 -or $text -match 'No changes detected') {
    Good 'no model change without its migration'
} elseif ($text -match 'Traceback|ImproperlyConfigured|OperationalError|Unknown command') {
    $out | ForEach-Object { Say ('  ' + $_) }
    Warn 'makemigrations could not run - check this by hand'
} else {
    $out | ForEach-Object { Say ('  ' + $_) }
    Bad 'a model changed without its migration'
    $failed++
}

Head 'Is your local database up to date?'
$out = & python manage.py migrate --check 2>&1
if ($LASTEXITCODE -eq 0) {
    Good 'every migration is applied locally'
} else {
    Warn 'your local database is missing a migration (Live migrates itself on deploy)'
    Say  '        To bring your local copy up to date:  python manage.py migrate'
}

if ($failed -and -not $Force) {
    Say ''
    Say '  Stopping. Nothing has been committed or pushed.'
    exit 1
}

# ---------------------------------------------------------------- commit
Head 'Commit'
& git add -A
if ($LASTEXITCODE -ne 0) { Bad 'git add failed'; exit 1 }

# The message goes through a file: quotes in a -Body paragraph would
# otherwise break the command line (see Push-PendingChanges.ps1).
$msgFile = Join-Path ([IO.Path]::GetTempPath()) ('alv-commit-' + [guid]::NewGuid().ToString('N') + '.txt')
try {
    $lines = New-Object System.Collections.Generic.List[string]
    $lines.Add($Message)
    foreach ($p in $Body) { $lines.Add(''); $lines.Add($p) }
    $lines.Add('')
    $lines.Add('Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>')
    [IO.File]::WriteAllText($msgFile, ($lines -join "`n"), (New-Object Text.UTF8Encoding $false))
    & git commit -q -F $msgFile
    $commitCode = $LASTEXITCODE
} finally {
    if (Test-Path $msgFile) { Remove-Item $msgFile -Force }
}
if ($commitCode -ne 0) { Bad 'git commit failed'; exit 1 }
Good ('committed: ' + $Message)

# ------------------------------------------------------------------ push
Head 'Push'
& git push origin $branch 2>&1 | ForEach-Object { Say ('  ' + $_) }
if ($LASTEXITCODE -ne 0) { Bad 'git push failed'; exit 1 }
Good 'pushed - Railway builds, migrates and deploys from here'

# ---------------------------------------------------------------- deploy
$deployed = $false
if (-not $NoWait) {
    Head 'Deploy'
    $want = ([string](& git rev-parse HEAD)).Trim().Substring(0, 7)
    $probe = ($Site.TrimEnd('/') + '/version/')
    Say ('  waiting for Live to run ' + $want + ' (up to ' + $WaitMinutes + ' min; Ctrl-C is safe)')
    $deadline = (Get-Date).AddMinutes($WaitMinutes)
    $seen = ''
    while ((Get-Date) -lt $deadline) {
        try {
            $got = ([string](Invoke-WebRequest -UseBasicParsing -TimeoutSec 15 -Uri $probe).Content).Trim()
        } catch {
            $got = '(no answer)'
        }
        if ($got -eq $want) { $deployed = $true; break }
        if ($got -ne $seen) {
            $seen = $got
            Say ('  ' + (Get-Date -Format 'HH:mm:ss') + '   live says: ' + $seen)
        }
        Start-Sleep -Seconds 15
    }
    if ($deployed) { Good ('DEPLOYED - Live is running ' + $want) }
    else { Warn ('not confirmed after ' + $WaitMinutes + ' min - live says: ' + $seen + '. Check Railway.') }
}

if ($Checks.Count -gt 0) {
    Write-Host ''
    Write-Host 'Test on Live:' -ForegroundColor Cyan
    for ($i = 0; $i -lt $Checks.Count; $i++) {
        Write-Host ('  {0}. {1}' -f ($i + 1), $Checks[$i])
    }
}
