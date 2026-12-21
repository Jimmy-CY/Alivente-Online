"""hub/parts.py - RA90, 20 Dec 2026. The parts of the one Alivente app.

Each part is a tile on the home screen and a shortcut on the icon, shown
only to someone with its permission (the same permission its pages
check). A part's line says what is on today; it never breaks the home
screen - if it cannot be worked out, the tile shows its plain words.

Passports, Celebrations and Recipes join here as their phone versions
are built (RA92 onwards).
"""
import logging

from django.utils import timezone

log = logging.getLogger(__name__)

# key, name, permission, where it opens, icon, colour, plain words
PARTS = [
    ('study', 'Study', 'auth.can_access_study_planner', '/study/today/',
     'study', '#0F7480', 'Lectures, deadlines and study'),
    ('wellness', 'Wellness', 'auth.can_access_wellness', '/wellness/',
     'leaf', '#4E7A5E', 'Habits, journal and workouts'),
    ('travel', 'Travel', 'auth.can_access_travel', '/travel/m/',
     'plane', '#0369A1', 'Trips, bookings and passes'),
    # RA92, 20 Dec 2026
    ('passports', 'Passports', 'auth.can_access_passports', '/app/passports/',
     'doc', '#2C4A7C', 'Documents and renewals'),
    # RA94, 20 Dec 2026
    ('celebrations', 'Celebrations', 'auth.can_access_celebrations',
     '/app/celebrations/', 'gift', '#9A2C66', 'Birthdays, name days and gifts'),
    # RA96, 20 Dec 2026
    ('recipes', 'Recipes', 'auth.can_access_recipes', '/app/recipes/',
     'book', '#A8492A', 'What shall we cook?'),
    # RB06, 21 Dec 2026 - the Share Tracker; only with its own right.
    ('investments', 'Investments', 'auth.can_access_investments', '/app/investments/',
     'chart', '#24584A', 'Your shares, today'),
]


def parts_for(user):
    """The parts this person may open, in home-screen order."""
    if not user.is_authenticated:
        return []
    return [p for p in PARTS if user.has_perm(p[2])]


def _study_line(user):
    from study import calendar as C
    from study.models import StudyProfile
    prof = StudyProfile.for_user(user)
    tz = C.zone(prof.time_zone)
    now = timezone.now().astimezone(tz)
    today = now.date()
    its = [o for o in C.items(user, today, today, tz, prof=prof)
           if getattr(o, 'kind', 'fixed') != 'due']
    if not its:
        return 'Nothing on today'
    later = sorted((o for o in its if o.end > now), key=lambda o: o.start)
    if not later:
        n = len(its)
        return '%d item%s today, all done' % (n, '' if n == 1 else 's')
    nxt = later[0]
    return '%s at %s' % (nxt.title, nxt.start.strftime('%H:%M'))


def _wellness_line(user):
    from wellness import habits as H
    from wellness.models import Habit, HabitLog
    today = timezone.localdate()
    left = 0
    for h in Habit.objects.filter(user=user, archived_at__isnull=True):
        done = set(HabitLog.objects.filter(habit=h, done=True)
                   .values_list('date', flat=True))
        if H.due_today(h, done, today) and today not in done:
            left += 1
    if left:
        return '%d habit%s left today' % (left, '' if left == 1 else 's')
    return 'All done for today'


def _travel_line(user):
    from travel.models import trips_for
    today = timezone.localdate()
    trips = trips_for(user).filter(end_date__gte=today).exclude(
        start_date__isnull=True).order_by('start_date')
    t = trips.first()
    if t is None:
        return 'No trip coming up'
    if t.start_date <= today:
        return 'On %s now' % t.name
    days = (t.start_date - today).days
    if days == 1:
        return '%s tomorrow' % t.name
    return '%s in %d days' % (t.name, days)


def _passports_line(user):
    from . import passports as PS
    due = PS.needing(user)
    if not due:
        return 'All up to date'
    if len(due) == 1:
        r = due[0]
        return '%s%s to renew' % (r['holder'] + '\u2019s ' if r['holder'] else '',
                                  r['kind'].lower())
    return '%d to renew' % len(due)


def _celebrations_line(user):
    from . import celebrations as CS
    rows = CS.coming(user, ahead=14)
    if not rows:
        return 'Nothing in the next two weeks'
    r = rows[0]
    kind = CS.KIND.get(r['e'].event_type, 'Celebration').lower()
    return '%s\u2019s %s %s' % (r['c'].name, kind, CS.in_words(r['left']))


def _recipes_line(user):
    from . import recipes as RS
    t = RS.tonight(user)
    if t:
        return 'Today: %s' % t[-1].recipe.recipe_name
    return 'What shall we cook?'


def _investments_line(user):
    """From the prices last fetched - the home screen never waits for Yahoo."""
    from investments import engine
    from investments.templatetags.invest import money, pct
    pf = engine.Portfolio(user)
    if not pf.holdings:
        return 'No shares yet'
    if not pf.priced:                      # no price or rate yet: no false total
        n = len(pf.holdings)
        return '%d holding%s' % (n, '' if n == 1 else 's')
    out = money(pf.value, pf.base)
    if pf.today_pct is not None:
        out += ' \u00b7 %s today' % pct(pf.today_pct)
    return out


LINES = {'investments': _investments_line, 'recipes': _recipes_line, 'study': _study_line, 'wellness': _wellness_line,
         'travel': _travel_line, 'passports': _passports_line,
         'celebrations': _celebrations_line}


def tiles(user):
    out = []
    for key, name, perm, url, icon, colour, words in parts_for(user):
        line = words
        try:
            line = LINES[key](user) or words
        except Exception:  # noqa: BLE001 - one part must never break home
            log.warning('Home line for %s failed', key, exc_info=True)
        out.append({'key': key, 'name': name, 'url': url, 'icon': icon,
                    'colour': colour, 'line': line})
    return out
