# -*- coding: utf-8 -*-
"""test_lease_rule.py - Section DB rounds DB-8 and DB-9, 2 Oct 2026.

ONE QUESTION, AND THE TWO ROUNDS IT TOOK TO ANSWER IT.

Demetri, on the dashboard: "The Expiring Leases section doesn't add up. The
section shows three expiring leases (with less than 90 days to go), but the
button only shows 2."

It was not arithmetic. Two functions answered two different questions, six
inches apart on one screen, under one name:

    PANEL   ending within a FIXED 90 days with no successor lease on the
            property                                            -> THREE
    BUTTON  today past (lease end minus the TENANT'S OWN renewal period)
            and the renewal still pending                       -> TWO

DB-8 PICKED THE PANEL'S RULE, AND THAT WAS THE WRONG ONE. Demetri, testing
it on Live the same afternoon:

    "Expiring Lease are determined by the Lease Agreement and the Tenant
     field: Renewal Period (in days). So we must remove the <= 90 from the
     Dashboard... I think that the Lease Renewal Report under Tenants is
     working correctly."

The button had been right all along. DB-9 reverses the direction and puts
every screen asking this question onto the renewal period.

AND IT WAS NEVER TWO RULES. IT WAS FOUR, measured while fixing it:

    Lease Renewal Report        today >= end - period          period or 30
    dashboard tile, pre-DB-8    today >= end - period          period or 0
    Declined Renewals tile      today >= end - period - 30     period or 0
    Lease expiries panel        ends within 90 days, no successor

A lease with no renewal period set was flagged THIRTY DAYS EARLIER by the
report than by the dashboard, and the Declined tile opened its window a
further month before either.

SECTION 1 IS THE CLAIM: one function decides the boundary, and four screens
call it rather than copying it. A copied rule is two rules again the first
time either is edited, which is how this started.

SECTION 2 IS THE QUESTION THAT KEEPS ITS OWN FUNCTION. expiring_no_successor
is UNCHANGED and still drives the Projections cash cliff, where "ends soon
with nobody signed to follow" is the right test and a notice period is
irrelevant. Two questions, two functions, both named for what they ask -
and this section asserts the dashboard no longer reaches for the wrong one.

SECTION 3 IS THE ARITHMETIC, on worked cases including Demetri's own:
Eleftheroupoleos ends 2026-11-30 with a 60-day period, so it must be
contacted by 2026-10-01 and is IN on 2026-10-02; Athens Second Floor at 90
days out on the same period is OUT, which is the whole 3-versus-2.

WHAT THIS SUITE CANNOT DO, SAID FIRST. It cannot tell you the count is 2 on
Live; that is a fact about the database, not the code. It asserts that ONE
function decides it, that every screen reads that one, and that the cash
cliff kept its own.
"""
# --- CONSOLE ENCODING ----------------------------------- 16 Sep 2026 --
# This file prints text it read out of the templates, and some of that
# text is not ASCII - projects/project_task_list.html carries a Greek
# heading behind the language switch, and it will not be the last. On
# Windows, Python writes stdout as cp1252 whenever it is not a UTF-8
# console, and cp1252 cannot encode Greek: the print itself raises
# UnicodeEncodeError and the run dies part-way through. A crash blocks a
# push exactly as hard as a failure and says far less about why.
#
# So keep the encoding the console really has - forcing UTF-8 only moves
# the problem to whoever decodes us - and change the ERROR HANDLER, so a
# character the console cannot draw arrives as a question mark instead of
# ending the run. stderr too, because a traceback is a print as well.
# Guarded, because stdout is not always a stream that can be told.
# See test_console_encoding.py.
import sys as _sys
for _stream in (_sys.stdout, _sys.stderr):
    try:
        _stream.reconfigure(errors='replace')
    except Exception:
        pass
# ------------------------------------------------------------------------
import os
import re
import sys
import ast
from datetime import date as _date, timedelta as _timedelta

ROOT = os.getcwd()
sys.path.insert(0, ROOT)
try:
    from alv_rounds import as_left_by
except Exception:
    as_left_by = None

# DB-9, 2 Oct 2026. The scope moves with the claims: `was()` now reads
# the state DB-8 LEFT, so the controls below can say the dashboard really
# did call the 90-day function the day before this round.
SUFFIX = '.bak_renewalwin'
ME = 'test_lease_rule.py'
PATCHER = 'apply_renewal_window.py'
PS1 = 'Push-PendingChanges.ps1'

VIEW = os.path.join(ROOT, 'pages', 'views', 'notifications_dashboard.py')
SVC = os.path.join(ROOT, 'pages', 'services', 'portfolio_insights.py')
HOME = os.path.join(ROOT, 'pages', 'templates', 'home.html')
NOTI = os.path.join(ROOT, 'pages', 'templates', 'notifications.html')

passed = failed = skipped = 0


def ok(cond, msg, detail=''):
    global passed, failed
    if cond:
        passed += 1
        print('  ok   %s' % msg)
    else:
        failed += 1
        print('  FAIL %s' % msg)
        if detail:
            for line in str(detail).split('\n')[:8]:
                print('         %s' % line)
    return cond


def skip(msg, why):
    global skipped
    skipped += 1
    print('  --   %s  (%s)' % (msg, why))


def read(p):
    with open(p, encoding='utf-8', errors='replace') as f:
        return f.read().replace('\r\n', '\n')


def head(t):
    print('\n' + '=' * 74 + '\n' + t + '\n' + '=' * 74)


def now(p):
    return as_left_by(p, SUFFIX, read) if as_left_by else read(p)


def was(p):
    return read(p + SUFFIX) if os.path.isfile(p + SUFFIX) else ''


V = now(VIEW)
TREE = ast.parse(V)
FNS = dict((n.name, n) for n in ast.walk(TREE)
           if isinstance(n, ast.FunctionDef))
SRC = ast.get_source_segment(V, FNS['get_expiring_leases']) \
    if 'get_expiring_leases' in FNS else ''

print('=' * 74)
print('%s - DB-9, ONE RENEWAL WINDOW' % ME)
print('=' * 74)

# ==========================================================================
head('1. ONE BOUNDARY, AND EVERY SCREEN CALLS IT')
# ==========================================================================
SVC = os.path.join(ROOT, 'pages', 'services', 'portfolio_insights.py')
RPT = os.path.join(ROOT, 'pages', 'views', 'issues.py')
SV = now(SVC)
STREE = ast.parse(SV)
SFNS = dict((n.name, n) for n in ast.walk(STREE)
            if isinstance(n, ast.FunctionDef))


def ssrc(name):
    return (ast.get_source_segment(SV, SFNS[name]) or '') if name in SFNS \
        else ''


ok('renewal_window_opens' in SFNS, 'portfolio_insights defines the boundary')
ok('renewal_due' in SFNS, '  and the list that uses it')
ok('RENEWAL_PERIOD_DEFAULT = 30' in SV,
   '  and the default is 30 - the Lease Renewal Report\'s, which is the '
   'screen Demetri confirmed is correct')
ok('RENEWAL_PERIOD_DEFAULT' in ssrc('renewal_window_opens'),
   '  named once and used, not repeated as a literal')

# NOBODY COMPUTES THE BOUNDARY THEMSELVES. The four readers, by name, each
# asked for the one thing that would prove it had its own copy.
DECLINED = 'get_declined_renewals'
for name, src, what in (
        ('get_expiring_leases', SRC, 'the Expiring Leases tile'),
        (DECLINED, ast.get_source_segment(V, FNS[DECLINED])
         if DECLINED in FNS else '', 'the Declined Renewals tile')):
    ok(bool(src), '%s is still there' % name)
    ok('renewal_due' in src, '%-24s calls renewal_due' % what)
    ok('cursor.execute' not in src,
       '%-24s   runs no query of its own' % '')
    ok('timedelta' not in src,
       '%-24s   and does no date arithmetic of its own' % '')

ok("status='pending'" in SRC, 'the tile asks for pending')
_dec = ast.get_source_segment(V, FNS[DECLINED]) if DECLINED in FNS else ''
ok("status='declined'" in _dec, 'and the declined tile asks for declined')

# THE REPORT - the screen that was already right - SHARES THE BOUNDARY AND
# KEEPS ITS OUTPUT. Both halves, because either one alone is the bug.
RP = now(RPT)
RTREE = ast.parse(RP)
RFNS = dict((n.name, n) for n in ast.walk(RTREE)
            if isinstance(n, ast.FunctionDef))
REP = ast.get_source_segment(RP, RFNS['lease_renewal_report']) \
    if 'lease_renewal_report' in RFNS else ''
ok(bool(REP), 'the Lease Renewal Report is still there')
ok('renewal_window_opens' in REP, '  and shares the boundary')
ok(not re.search(r'(?m)^(?!\s*#).*today >= warning_date', REP),
   '  and no longer makes its own comparison')
if was(RPT):
    WR = was(RPT)
    WREP = ast.get_source_segment(
        WR, dict((n.name, n) for n in ast.walk(ast.parse(WR))
                 if isinstance(n, ast.FunctionDef))['lease_renewal_report'])
    _k = lambda s: sorted(set(re.findall(r"'(\w+)':", s)))
    ok(_k(REP) == _k(WREP),
       '  and builds the same %d keys it did before - the screen that was '
       'correct did not move' % len(_k(REP)),
       'was %s\nnow %s' % (_k(WREP), _k(REP)))
else:
    skip('the report control', 'no %s backup' % SUFFIX)

# THE PANEL AND THE TILE READ ONE LIST, which was the original complaint.
ORC = ssrc('portfolio_insights')
ok("expiring = renewal_due(today, status='pending')" in ORC,
   'the Home panel lists renewal_due - the same rows the tile counts')

# ==========================================================================
head('2. THE CASH CLIFF KEEPS ITS OWN FUNCTION')
# ==========================================================================
# expiring_no_successor asks a DIFFERENT question - when does contracted
# income drop off - for which a fixed horizon is right and a notice period
# is irrelevant. DB-9 must not have touched it.
ok('expiring_no_successor' in SFNS, 'expiring_no_successor is still defined')
if was(SVC):
    WS = was(SVC)
    WSF = dict((n.name, n) for n in ast.walk(ast.parse(WS))
               if isinstance(n, ast.FunctionDef))
    ok('expiring_no_successor' in WSF
       and ast.get_source_segment(WS, WSF['expiring_no_successor'])
       == ssrc('expiring_no_successor'),
       '  and is byte-identical to before this round')
else:
    skip('the cash cliff control', 'no %s backup' % SUFFIX)
ok('cliff = expiring_no_successor' in ORC,
   'the orchestrator still computes the cliff')
ok('build_brief(projection, cliff' in ORC,
   '  and the brief still reasons about it, not about the renewal list')

# AND THE DASHBOARD NO LONGER REACHES FOR IT.
ok('expiring_no_successor' not in V,
   'the dashboard does not call the cash-cliff function at all')
ok('_get_expiring_leases_before_db8' not in V,
   'and DB-8\'s kept-uncalled rule is gone - DB-9 restored what it was '
   'keeping, so it has nothing left to keep')
if was(VIEW):
    W = was(VIEW)
    ok('expiring_no_successor' in W,
       'CONTROL: the day before, the tile really did call the 90-day '
       'function')
    ok('_get_expiring_leases_before_db8' in W,
       '  and DB-8\'s kept rule really was there')
else:
    skip('the view controls', 'no %s backup' % SUFFIX)

# ==========================================================================
head('3. THE ARITHMETIC, ON WORKED CASES')
# ==========================================================================
# The boundary is pure - a date, a number and a date - so it can be run
# here without Django, against cases that include Demetri's own rows.
_RW = ssrc('renewal_window_opens')
_ns = {'date': _date, 'timedelta': _timedelta, 'RENEWAL_PERIOD_DEFAULT': 30}
try:
    exec(compile(_RW, '<renewal_window_opens>', 'exec'), _ns)
    _f = _ns['renewal_window_opens']
except Exception as e:
    _f = None
    ok(False, 'the boundary runs on its own', e)

if _f:
    TODAY = _date(2026, 10, 2)
    for end, period, want, why in (
            (_date(2026, 11, 30), 60, True,
             'Eleftheroupoleos: contact by 2026-10-01, reached'),
            (_date(2026, 12, 31), 60, False,
             '90 days out on a 60-day period - OUT. This is the 3 vs 2'),
            (_date(2026, 10, 2), 0, True,
             'a zero period on the last day - in'),
            (_date(2026, 10, 3), 0, False,
             'a zero period a day early - out'),
            (_date(2026, 11, 1), None, True,
             'no period set, 30 days out - IN, because the default is 30'),
            (_date(2026, 11, 2), None, False,
             'no period set, 31 days out - out'),
            (_date(2026, 9, 1), 60, True,
             'already past its end date - still in, it has not been dealt '
             'with'),
            (None, 60, False, 'no lease end date - the window never opens')):
        ok(_f(end, period, TODAY) == want,
           '%-12s period %-4s -> %-5s  %s'
           % (end or 'no end', period, want, why),
           'got %s' % _f(end, period, TODAY))

    # THE CONTROL: the OLD dashboard default would have answered the fifth
    # case differently, which is the thirty-day gap this round closed.
    _ns0 = dict(_ns)
    _ns0['RENEWAL_PERIOD_DEFAULT'] = 0
    exec(compile(_RW, '<zero-default>', 'exec'), _ns0)
    ok(_ns0['renewal_window_opens'](_date(2026, 11, 1), None,
                                    _date(2026, 10, 2)) is False,
       'CONTROL: with the dashboard\'s old default of 0 that same lease '
       'was OUT - a month of warning, lost to a default')

# ==========================================================================
head('4. NEITHER TABLE READS A KEY THE RULE NO LONGER PRODUCES')
# ==========================================================================
produced = set(re.findall(r"'(\w+)':", SRC))
for k in ('prop_name', 'prop_country', 'tenant_name', 'lease_end_date',
          'days_to_end', 'renewal_status', 'renewal_date'):
    ok(k in produced, 'the mapping produces %s' % k, sorted(produced))

ANCHOR = {HOME: 'function buildExpiringContent',
          NOTI: 'const items = this.data.expiringLeases'}
for path, label in ((HOME, 'home.html'), (NOTI, 'notifications.html')):
    body = now(path)
    i = body.find(ANCHOR[path])
    if i < 0:
        skip('%s' % label, 'no builder to anchor on')
        continue
    j = body.find('</table>', i)
    seg = body[i:j if j > i else i + 2500]
    seg = re.sub(r'<!--.*?-->', '', seg, flags=re.S)
    seg = re.sub(r'/\*.*?\*/', '', seg, flags=re.S)
    used = set(re.findall(r'item\.(\w+)', seg))
    ok(not (used - produced), '%-20s reads only keys the rule produces'
       % label, sorted(used - produced))
    ok('days_to_end' in used, '  and shows days_to_end, as the panel does')
    ok(not re.search(r'status-warning">PENDING<', seg),
       '  with no hard-coded PENDING')
    ok('Renewal Due By' not in body and 'Days to End' in body,
       '  and its heading reads Days to End')

# AND THE PANEL'S SUBTITLE DESCRIBES THE RULE IT NOW USES. A heading that
# names the old rule is the same defect as a column that reads a key the
# rule stopped producing - prose that has come loose from the code.
_h = now(HOME)
ok('Inside their renewal period' in _h,
   'the Lease expiries card says what it now shows')
ok(not re.search(r'ins-card__sub[^\n]*90 days', _h),
   '  and no longer claims the 90-day rule')

# ==========================================================================
head('4. REGISTERED, AND THE PUSH GATE STILL RESOLVES')
# ==========================================================================
ps = read(os.path.join(ROOT, PS1))
ok("'%s'" % ME in ps, '%s is in $suites' % ME)
ok(os.path.isfile(os.path.join(ROOT, PATCHER)), '%s is on disk' % PATCHER)
try:
    from alv_rounds import ROUNDS
    ok(SUFFIX in ROUNDS, '%s is in ROUNDS' % SUFFIX)
    ok(ROUNDS.index(SUFFIX) > ROUNDS.index('.bak_mealrow'),
       '  and AFTER .bak_mealrow, the round it followed')
except Exception as e:
    skip('ROUNDS', str(e))

_Q = r"'((?:[^']|'')*)'|\"((?:[^\"]|\"\")*)\""
SF = re.compile(r"\b(File|Text|What)\s*=\s*(?:%s)" % _Q)
SG = re.compile(r"\b(Absent|Code)\s*=\s*\$(true|false)")
rows = []
for line in ps.split('\n'):
    if '@{' not in line or 'File' not in line:
        continue
    f = {}
    for k, sq, dq in SF.findall(line):
        f[k] = sq.replace("''", "'") if sq else dq.replace('""', '"')
    for k, v in SG.findall(line):
        f[k] = (v == 'true')
    if 'File' in f and 'Text' in f:
        rows.append(f)
rawrows = len(re.findall(r'@\{ *File *=', ps))
ok(len(rows) == rawrows,
   'the sentinel table parses %d of %d rows' % (len(rows), rawrows))


def _strip(x):
    x = re.sub(r'<!--.*?-->', '', x, flags=re.S)
    x = re.sub(r'\{#.*?#\}', '', x, flags=re.S)
    x = re.sub(r'/\*.*?\*/', '', x, flags=re.S)
    x = re.sub(r'(?m)^\s*//.*$', '', x)
    return re.sub(r'(?m)^\s*#.*$', '', x)


stale = []
for r in rows:
    p = os.path.join(ROOT, *r['File'].replace('\\', '/').split('/'))
    if not os.path.isfile(p):
        stale.append('%s FILE MISSING' % r['File'])
        continue
    b = read(p)
    if r.get('Code'):
        b = _strip(b)
    if (r['Text'].lower() in b.lower()) != (not r.get('Absent')):
        stale.append('%s %s %r' % (r['File'],
                     'NOT FOUND' if not r.get('Absent') else 'IS BACK',
                     r['Text'][:46]))
ok(not stale, 'and all %d of them still resolve' % len(rows),
   '\n'.join(stale[:6]))
print('\n    $suites now lists %d suite(s).'
      % len(re.findall(r"'test_[a-z0-9_]+\.py'", ps)))

print('')
print('=' * 74)
print('  %d passed, %d failed, %d skipped' % (passed, failed, skipped))
print('=' * 74)
sys.exit(1 if failed else 0)

