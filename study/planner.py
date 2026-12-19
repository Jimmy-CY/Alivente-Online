"""study/planner.py - RA83, 19 Dec 2026. Plan my week.

A PURE FUNCTION: plan() reads the person's settings, their fixed items,
the sessions already accepted and the tasks still to place, and returns
draft sessions and warnings. It writes nothing; the view turns the result
into a Proposal the person can Accept or Discard (R31).

THE RULES (the spec's "Planner rules", 19 Dec):
  1. Tasks with time still to place are planned, each up to its own
     complete-by date.
  2. Earliest target first; Important first among equal dates; then the
     bigger job first.
  3. Target = complete-by minus "aim to finish early" (default 1 day).
  4. Study goes only inside each day's window, never on a day off, around
     fixed items and accepted sessions padded by the break between
     activities, and never past the day's study time (R39).
  5. A session's clock time includes its long-task breaks (R33).
     No session shorter than the shortest-session setting (R34).
  6. Spread over the days (the default): one session per task per day,
     sized so the task spreads over the days it has. As soon as possible
     (RA84, per task or by default in Settings): as much as fits, from the
     first free time on, as many sessions a day as the study time allows.
  7. When it does not fit: the due date itself, then over the day's study
     time, then up to 2 h past the window - each with a warning - and what
     is still left is reported short (R32).
"""
import datetime as dt
import math
from dataclasses import dataclass, field

STEP = 15                     # minutes: sessions start on the quarter hour
LATE_EXTRA = 120              # how far past the window the last pass may go


def wall(work, prof):
    """Clock minutes for `work` minutes with the long-task breaks."""
    if not prof.long_break_min or not prof.long_break_every_min:
        return work
    n = max(0, -(-work // prof.long_break_every_min) - 1)
    return work + n * prof.long_break_min


def work_in(clock, prof):
    """The most work that fits in `clock` minutes with its breaks."""
    w = clock
    while w > 0 and wall(w, prof) > clock:
        w -= 5
    return max(0, w)


@dataclass
class Draft:
    task: object
    start: dt.datetime            # aware, local
    work: int                     # minutes of work
    clock: int                    # minutes on the clock, breaks included
    late: bool = False            # after the target (on the due date)
    over_cap: bool = False        # past the day's study time
    outside: bool = False         # past the window

    @property
    def end(self):
        return self.start + dt.timedelta(minutes=self.clock)


@dataclass
class Result:
    drafts: list = field(default_factory=list)
    warnings: list = field(default_factory=list)   # [(task, kind, text)]
    short: dict = field(default_factory=dict)      # task.pk -> minutes


def _ceil15(t):
    m = t.minute % STEP
    t = t.replace(second=0, microsecond=0)
    return t if m == 0 else t + dt.timedelta(minutes=STEP - m)


def _free(day_start, day_end, busy, pad):
    """Free stretches between day_start and day_end, busy padded."""
    spans = sorted((max(day_start, a - pad), min(day_end, b + pad))
                   for a, b in busy if b + pad > day_start and
                   a - pad < day_end)
    out, cur = [], day_start
    for a, b in spans:
        if a > cur:
            out.append((cur, a))
        cur = max(cur, b)
    if cur < day_end:
        out.append((cur, day_end))
    return [(_ceil15(a), b) for a, b in out if _ceil15(a) < b]


def plan(prof, windows, off_days, busy, used, tasks, now, tz,
         task_days=None):
    """
    prof      StudyProfile (breaks, shortest session, finish early)
    windows   {weekday: DayAllowance}
    off_days  set of dates with no study
    busy      [(start, end)] aware local - fixed items and accepted sessions
    used      {date: minutes} of study already accepted on that day
    tasks     [(task, minutes_to_place)]
    now       aware local datetime
    task_days {task.pk: set of dates} that already hold an accepted
              session of that task - spreading leaves them alone (RA84)
    """
    task_days = task_days or {}
    res = Result()
    busy = list(busy)
    used = dict(used)
    pad = dt.timedelta(minutes=prof.break_between_min)
    shortest = max(STEP, prof.shortest_session_min)
    today = now.date()

    def order(item):
        t, left = item
        target = t.complete_by - dt.timedelta(days=prof.finish_early_days)
        return (max(today, target), not t.important, -left, t.pk)

    for task, left in sorted(tasks, key=order):
        if left <= 0:
            continue
        due = task.complete_by
        target = max(today, due - dt.timedelta(days=prof.finish_early_days))
        if due < today:
            res.warnings.append((task, 'overdue',
                                 '%s was due on %s; planned from today.'
                                 % (task.title, due.strftime('%a %d %b'))))
            due = target = today
        placed_any = False
        asap = (getattr(task, 'plan_style', '') or
                getattr(prof, 'plan_style', 'spread')) == 'asap'
        passes = [('normal', target), ('late', due), ('over_cap', due),
                  ('outside', due)]
        for mode, last in passes:
            if left <= 0:
                break
            if mode == 'late' and last == target:
                continue
            days = [today + dt.timedelta(days=i)
                    for i in range((last - today).days + 1)]
            days = [d for d in days if d not in off_days and
                    windows.get(d.weekday()) and
                    windows[d.weekday()].is_on]
            if not days:
                continue
            # Spread: aim for an even share a day, never under the
            # shortest session.
            share = left if asap else max(
                shortest, int(math.ceil(left / len(days) / STEP) * STEP))
            for d in days:
                if left <= 0:
                    break
                w = windows[d.weekday()]
                ws = dt.datetime.combine(d, w.window_start).replace(
                    tzinfo=tz)
                we = dt.datetime.combine(d, w.window_end).replace(
                    tzinfo=tz)
                if mode == 'outside':
                    we = min(we + dt.timedelta(minutes=LATE_EXTRA),
                             dt.datetime.combine(d, dt.time(23, 45))
                             .replace(tzinfo=tz))
                if d == today:
                    ws = max(ws, _ceil15(now))
                if ws >= we:
                    continue
                # As soon as possible fills every gap in a day it can;
                # spreading places one session and moves on.
                for _round in range(8 if asap else 1):
                    if left <= 0:
                        break
                    cap = w.usable_minutes - used.get(d, 0)
                    if mode in ('over_cap', 'outside'):
                        cap = 24 * 60
                    if cap < shortest:
                        break
                    # One session per task per day in the first passes, when
                    # spreading.
                    if not asap and mode in ('normal', 'late') and (
                            d in task_days.get(task.pk, ()) or any(
                                x.task is task and x.start.date() == d
                                for x in res.drafts)):
                        break
                    want = min(left, share if mode == 'normal' else left)
                    # Never leave a scrap shorter than the shortest session:
                    # take it all now if the scrap would be under it.
                    if 0 < left - want < shortest:
                        want = left
                    gaps = []
                    for a, b in _free(ws, we, busy, pad):
                        room = min(int((b - a).total_seconds() // 60), cap)
                        gaps.append((a, room, work_in(room, prof)))
                    # The first gap that holds the whole of `want`; failing
                    # that, the one that holds the most.
                    pick = next((g for g in gaps if g[2] >= want), None)
                    if pick is None and gaps:
                        pick = max(gaps, key=lambda g: g[2])
                    if pick is not None:
                        a, room, fits = pick
                        work = (min(want, fits) // 5) * 5
                        rest = left - work
                        if 0 < rest < shortest:
                            # Leave at least a shortest session for later.
                            work = ((left - shortest) // 5) * 5
                        if work < min(shortest, left) or work <= 0:
                            pick = None
                    if pick is None:
                        break
                    for a, room, fits in [pick]:
                        clock = wall(work, prof)
                        dft = Draft(task, a, work, clock,
                                    late=d > target,
                                    over_cap=mode in ('over_cap', 'outside') and
                                    clock > w.usable_minutes - used.get(d, 0),
                                    outside=mode == 'outside' and
                                    a + dt.timedelta(minutes=clock) >
                                    dt.datetime.combine(
                                        d, w.window_end).replace(tzinfo=tz))
                        res.drafts.append(dft)
                        busy.append((dft.start, dft.end))
                        used[d] = used.get(d, 0) + clock
                        left -= work
                        placed_any = True
        mine = [x for x in res.drafts if x.task is task]
        if any(x.late for x in mine):
            res.warnings.append((task, 'late',
                                 '%s: finishing on the due date rather than '
                                 '%s early.' % (task.title, _days_word(
                                     prof.finish_early_days))))
        if any(x.over_cap for x in mine):
            res.warnings.append((task, 'over_cap',
                                 '%s: goes over the study time you set for '
                                 'a day.' % task.title))
        if any(x.outside for x in mine):
            res.warnings.append((task, 'outside',
                                 '%s: runs past a day\'s study window.'
                                 % task.title))
        if left > 0:
            res.short[task.pk] = left
            res.warnings.append((task, 'short',
                                 '%s doesn\'t fit before %s: %s still to '
                                 'find. Free up time, move the date or '
                                 'shorten it.' % (
                                     task.title,
                                     task.complete_by.strftime('%a %d %b'),
                                     _hm(left))))
        if not placed_any and left > 0:
            pass
    res.drafts.sort(key=lambda x: x.start)
    return res


def _days_word(n):
    return '1 day' if n == 1 else '%d days' % n


def _hm(m):
    h, r = divmod(int(m), 60)
    if not h:
        return '%d min' % r
    return '%d h' % h + (' %02d' % r if r else '')
