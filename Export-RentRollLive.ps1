<#
.SYNOPSIS
    Read-only. Exports what the Rent Roll needs from LIVE to a JSON file
    OUTSIDE the repo, so Claude can render the new Rent Roll with your real
    data before anything is pushed.

.DESCRIPTION
    On the railway ssh house pattern (as Show-LineYear.ps1): the Python
    below is sent base64, run on Live, and prints JSON; this script writes
    that JSON to ..\travel_samples\rent_roll_live.json - outside the repo.

    What it reads, and nothing more:
      * active properties: name, country, available-for-rent, include-in-
        occupancy, floor area, levy
      * their tenancies: tenant name as displayed, lease start/end, rent,
        levy, deposit, payment terms, whether a lease agreement is uploaded
      * ID / passport and company-registration numbers only as a short
        one-way hash - enough to tell "same tenant" from "new tenant",
        never the number itself
      * for no-lease (seasonal) properties: the Revenue-table budget per
        month for this year and the next three, as the P&L reads it
    No e-mails, phones, addresses or documents. No write, no save, nothing
    left behind on Live.

.EXAMPLE
    .\Export-RentRollLive.ps1
#>
[CmdletBinding()]
param([string] $Service = "")

$ErrorActionPreference = 'Stop'
if (-not (Get-Command railway -ErrorAction SilentlyContinue)) {
    Write-Host "!!  Railway CLI not found. Install: npm i -g @railway/cli" -ForegroundColor Red
    exit 1
}

$python = @'
import os, sys, json, hashlib, datetime
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mysite.settings')
sys.path.insert(0, '.')
import django
django.setup()
from django.db import connection
from pages.models import props, tenant, revenue, lease_revenue_rows

MONTHS = ['jan','feb','mar','apr','may','jun','jul','aug','sep','oct','nov','dec']
def h(v):
    v = ' '.join(str(v or '').lower().split())
    return hashlib.sha256(v.encode()).hexdigest()[:16] if v else ''
def d(v):
    return v.isoformat() if v else None

db = connection.settings_dict
out = {'database': '%s @ %s' % (db.get('NAME'), db.get('HOST') or 'local'),
       'exported': datetime.datetime.now().isoformat(timespec='seconds'),
       'props': [], 'tenants': [], 'season': {}}
P = list(props.objects.filter(prop_status='Active'))
for p in P:
    out['props'].append({'id': p.prop_id, 'name': p.prop_name,
        'country': p.prop_country, 'avail': p.prop_available_for_rent,
        'occ': bool(p.prop_include_in_occupancy),
        'area': p.prop_floor_area, 'levy': p.prop_levies})
leased = set()
for t in tenant.objects.filter(prop__in=P):
    leased.add(t.prop_id)
    out['tenants'].append({'id': t.pk, 'prop': t.prop_id,
        'name': t.tenant_display_name,
        'start': d(t.tenant_lease_start_date), 'end': d(t.tenant_lease_end_date),
        'rent': t.tenant_rent, 'levy': t.tenant_levies,
        'deposit': t.tenant_deposit, 'terms': t.tenant_payment_terms,
        'signed': bool(t.tenant_lease_agreement),
        'idh': h(getattr(t, 'tenant_id_number', '')),
        'regh': h(getattr(t, 'tenant_company_reg_no', ''))})
y0 = datetime.date.today().year
for p in P:
    if p.prop_id in leased:
        continue
    if not revenue.objects.filter(prop=p).exists() and p.prop_include_in_occupancy:
        continue
    yrs = {}
    for y in range(y0, y0 + 4):
        tot = [0.0] * 12
        for r in lease_revenue_rows(p, y):
            for i, m in enumerate(MONTHS):
                tot[i] += float(getattr(r, 'revenue_' + m, 0) or 0)
        yrs[str(y)] = tot
    out['season'][str(p.prop_id)] = yrs
print('@@JSON@@' + json.dumps(out, default=str))
'@

$b64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($python))
$remote = "echo '$b64' | base64 -d > /tmp/rrexport.py && python /tmp/rrexport.py; rc=`$?; rm -f /tmp/rrexport.py; exit `$rc"
$railwayArgs = @('ssh')
if ($Service) { $railwayArgs += @('--service', $Service) }
$railwayArgs += $remote

Write-Host "==> Reading Rent Roll data from Live (read-only)" -ForegroundColor Cyan
$raw = & railway @railwayArgs 2>&1 | Out-String
$code = $LASTEXITCODE
$line = ($raw -split "`r?`n" | Where-Object { $_ -like '@@JSON@@*' } | Select-Object -First 1)
if ($code -ne 0 -or -not $line) {
    Write-Host $raw
    Write-Host "!!  No data came back (railway ssh exit $code). Nothing was written." -ForegroundColor Red
    exit 1
}
$json = $line.Substring(8)
$dest = Join-Path (Split-Path $PSScriptRoot -Parent) 'travel_samples\rent_roll_live.json'
[IO.File]::WriteAllText($dest, $json, (New-Object Text.UTF8Encoding($false)))
$obj = $json | ConvertFrom-Json
Write-Host ("    database : {0}" -f $obj.database)
Write-Host ("    {0} properties, {1} tenancies, {2} seasonal" -f $obj.props.Count, $obj.tenants.Count, ($obj.season.PSObject.Properties | Measure-Object).Count)
Write-Host "==> Written to $dest (outside the repo). Nothing on Live was changed." -ForegroundColor Cyan
