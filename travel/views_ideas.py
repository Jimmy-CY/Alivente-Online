"""TR-12, 17 Nov 2026 - Suggest things to do: the pages.

setup    which cities (from the hotel stays, all ticked; + Another city for
         a day trip) and what you like (Demetri: "Museums, parks,
         Neighbourhoods, streets, Buildings, Tourist Attractions, etc.").
ideas    while they are found, then the suggestions to read and tick
         (Demetri: "The user must then read up on these (short blurb) and
         then tick which ones they want to add to their Things to Do").
add      the ticked ones into Things to do, each looked up on the web.
hide     Not interested - and Show them, to bring one back.
more     Show me more for one city - never repeating one.
The rules are in travel/ideas.py.
"""
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from . import ideas as ID
from .models import Idea
from .views import span, travel_view
from .views_places import _trip


# RA10, 21 Nov 2026 - the reasons a suggestion is outside what you asked
# for, in the order their groups are shown. Not found on Google is not one:
# it stays with the rest, with its note.
OUTSIDE = {'far': 'Further from the centre than you asked',
           'closed': 'Closed on your days',
           'temp': 'Temporarily closed'}


def _phone(request):
    return request.resolver_match.url_name.startswith('m_')


def _show(request, name, ctx):
    if _phone(request):
        from .phone import page
        return page(request, 'travel/m/%s' % name, ctx)
    return render(request, 'travel/%s' % name, ctx)


def _url(request, name, *args):
    return reverse('travel:%s%s' % ('m_' if _phone(request) else '', name),
                   args=args)


def _wish_url(request, t):
    if _phone(request):
        return reverse('travel:m_trip', args=[t.pk]) + '?tab=wish'
    return reverse('travel:trip_wishlist', args=[t.pk])


def _gq(request):
    """RA09 - what is left of the Google allowance (only with a key)."""
    from . import gplaces as G
    from . import gquota
    if not G.key():
        return {}
    return {'gq': gquota.usage(), 'gq_admin': request.user.is_superuser}


def _base(request, t):
    gq = _gq(request)
    return {'trip': t, 'tab': 'wish', 'sub': 'wish', **gq,
            # RA09 - suggestions waiting for a Google check.
            'n_waiting': ID.waiting(t).count() if gq else 0,
            'recheck_url': _url(request, 'ideas_recheck', t.pk),
            'back': _wish_url(request, t), 'per_city': ID.PER_CITY,
            'setup_url': _url(request, 'ideas_setup', t.pk),
            'add_url': _url(request, 'ideas_add', t.pk),
            'hide_url': _url(request, 'ideas_hide', t.pk),
            'more_url': _url(request, 'ideas_more', t.pk),
            # RA48 - Add a category
            'also_url': _url(request, 'ideas_also', t.pk)}


def _city_rows(t, answers):
    bookings = list(t.bookings.all())
    start, end = span(t, bookings)
    rows = []
    chosen = set(c.lower() for c in answers.get('cities') or [])
    for c in ID.cities_of(t, bookings):
        c = dict(c)
        c['on'] = not chosen or c['name'].lower() in chosen
        rows.append(c)
    names = set(c['name'].lower() for c in rows)
    extra = [x for x in answers.get('cities') or [] if x.lower() not in
             names]
    return rows, extra, start, end


def _km(v):
    v = (v or '').strip().lower().replace('km', '').strip()
    try:
        n = int(float(v))
    except ValueError:
        return None
    return n if 1 <= n <= 500 else None


@travel_view
def setup(request, trip_id):
    t = _trip(request, trip_id)
    last = ID.last_answers(t)
    if request.method == 'POST':
        P = request.POST
        cities = [c.strip()[:80] for c in P.getlist('city') if c.strip()]
        for c in (P.get('other') or '').replace(';', ',').split(','):
            c = ' '.join(c.split())[:80]
            if c and c.lower() not in [x.lower() for x in cities]:
                cities.append(c)
        answers = {
            'cities': cities[:8],
            'interests': [k for k in P.getlist('interest')
                          if k in ID.LABEL] or list(ID.DEFAULT),
            'style': P.get('style') if P.get('style') in dict(
                (k, n) for k, n, _s in ID.STYLES) else 'mix',
            'extra': ' '.join((P.get('extra') or '').split())[:200],
            # RA03 - how far from the centre; blank is any distance.
            'km': _km(P.get('km')),
        }
        if not answers['cities']:
            messages.error(request, 'Tick a city, or type one under '
                                    '+ Another city.')
            return redirect(_url(request, 'ideas_setup', t.pk))
        job = ID.begin(t, request.user, answers)
        ID.start(job)
        return redirect(_url(request, 'ideas', t.pk))
    rows, extra, start, end = _city_rows(t, last)
    on = set(last.get('interests') or ID.DEFAULT)
    ctx = _base(request, t)
    ctx.update({
        'cities': rows, 'extra_cities': extra,
        'interests': [{'key': k, 'name': n, 'on': k in on}
                      for k, n, _w in ID.INTERESTS],
        'styles': ID.STYLES, 'style': last.get('style') or 'mix',
        'extra': last.get('extra') or '',
        'km': last.get('km') or '', 'km_picks': ID.KM_PICKS,
        'again': bool(last),
        'trip_start': start, 'trip_end': end})
    return _show(request, 'ideas_setup.html', ctx)


@travel_view
def ideas(request, trip_id):
    t = _trip(request, trip_id)
    ctx = _base(request, t)
    job = ID.open_run(t)
    if job is not None:
        prog = job.progress or {}
        ctx.update({'job': job, 'rows': [
            {'city': c, 'state': s, 'count': t.ideas.filter(
                run=job, city=c).count()} for c, s in prog.items()]})
        return _show(request, 'ideas_working.html', ctx)
    all_ideas = list(t.ideas.all())
    if not all_ideas and not t.idea_runs.exists():
        return redirect(_url(request, 'ideas_setup', t.pk))
    show_hidden = request.GET.get('hidden') == '1'
    city = request.GET.get('city') or ''
    ticked = set(x for x in (request.GET.get('t') or '').split(',')
                 if x.isdigit())
    order = []
    for i in all_ideas:
        if i.city not in order:
            order.append(i.city)
    shown = [i for i in all_ideas if i.state == '']
    # TR-14 (Demetri, 17 Nov: "it is not clear which ones are new? Maybe we
    # should always mark the new ones added with a new label each time"):
    # what the latest Show me more brought is marked New - until the next.
    latest = t.idea_runs.first()
    fresh = latest.pk if latest and latest.more else None
    first_new = None
    for i in all_ideas:
        i.new = fresh is not None and i.run_id == fresh
        # RA11, 22 Nov 2026 - the kind of thing to do, as an icon.
        i.icon = i.interest if i.interest in ID.LABEL else 'other'
        i.cat = ID.LABEL.get(i.interest, 'Other')
    # RA10, 21 Nov 2026 - outside what you asked for (too far, closed on
    # your days, temporarily closed) goes to its own closed section at the
    # end of the city (Demetri: "Let's put this in RA10. Let's start it
    # closed for now."), so Go to the first goes to one that fits if any.
    for i in sorted(all_ideas, key=lambda i: i.flag in OUTSIDE):
        if i.new and i.state == '' and first_new is None:
            first_new = i.pk
    counts = [{'city': c, 'n': sum(1 for i in shown if i.city == c)}
              for c in order]
    groups = []
    for c in order:
        if city and c != city:
            continue
        mine = [i for i in all_ideas if i.city == c and (
            i.state == '' or (show_hidden and i.state == 'hidden'))]
        for i in mine:
            i.ticked = str(i.pk) in ticked
        fits = [i for i in mine if i.flag not in OUTSIDE]
        by = []
        for k, n, _w in ID.INTERESTS + [('', 'Other', '')]:
            these = [i for i in fits if (i.interest or '') == k or (
                k == '' and i.interest not in ID.LABEL)]
            if these:
                by.append({'name': n, 'ideas': these, 'k': k or 'other'})
        out = []                        # RA10 - grouped by why
        for f, n in OUTSIDE.items():
            these = [i for i in mine if i.flag == f]
            if these:
                out.append({'name': n, 'ideas': these})
        n_out = sum(len(b['ideas']) for b in out)
        groups.append({'city': c, 'by': by, 'out': out, 'n_out': n_out,
                       'out_open': any(i.ticked for b in out
                                       for i in b['ideas']) or any(
                           i.pk == first_new for b in out
                           for i in b['ideas']),
                       'n': sum(1 for i in mine if i.state == ''),
                       'added': sum(1 for i in all_ideas if i.city == c
                                    and i.state == 'added')})
    last = t.idea_runs.first()
    failed = []
    if last and last.progress:
        failed = [c for c, s in last.progress.items() if s == 'failed']
    ctx.update({
        'groups': groups, 'counts': counts, 'city': city,
        'hidden': sum(1 for i in all_ideas if i.state == 'hidden'),
        'show_hidden': show_hidden, 'left': len(shown),
        'failed': failed, 'error': last.error if last and failed else '',
        'saved': last.created_at if last else None,
        'ticked_n': len(ticked),
        'n_new': sum(1 for i in shown if i.new), 'first_new': first_new,
        'n_new_out': sum(1 for i in shown if i.new and i.flag in OUTSIDE),
        # RA03 - said when the opening days and distances were not
        # checked on Google (no key yet).
        'unchecked': bool(last) and (last.answers or {}).get(
            'checked') is False,
        'km': (ID.last_answers(t) or {}).get('km'),
        # RA48 - the categories you could still add, and what a new one
        # brought ("for Restaurants" rather than for a city).
        'also_choices': ID.not_asked(t),
        'new_for': ', '.join(ID.LABEL.get(k, k) for k in (
            latest.answers or {}).get('also') or []) if fresh else '',
        'new_city': (latest.answers or {}).get('more') or
        next(iter(latest.progress or {}), '') if fresh else ''})
    return _show(request, 'ideas.html', ctx)


def _back(request, t, extra='', anchor=''):
    q = []
    c = request.POST.get('city_f') or ''
    if c:
        from urllib.parse import quote
        q.append('city=' + quote(c))
    if request.POST.get('hidden_f') == '1':
        q.append('hidden=1')
    keep = [x for x in request.POST.getlist('idea') if x.isdigit()]
    if keep:
        q.append('t=' + ','.join(keep))
    if extra:
        q.append(extra)
    return redirect(_url(request, 'ideas', t.pk) + ('?' + '&'.join(q)
                                                    if q else '') +
                    ('#' + anchor if anchor else ''))


@require_POST
@travel_view
def add(request, trip_id):
    t = _trip(request, trip_id)
    ids = [int(x) for x in request.POST.getlist('idea') if x.isdigit()]
    if not ids:
        messages.error(request, 'Tick the ones you want first.')
        return _back(request, t)
    n = ID.add(t, ids, request.user)
    return redirect(_wish_url(request, t) + ('&' if _phone(request) else
                                             '?') + 'added=%d' % n)


@require_POST
@travel_view
def recheck(request, trip_id):
    """RA09, 21 Nov 2026 - Check them now: suggestions made while Google's
    allowance was used up, checked on Google today if there is room."""
    from . import gplaces as G
    from . import gquota
    t = _trip(request, trip_id)
    n = ID.waiting(t).count()
    u = gquota.usage()
    if not n or not G.key():
        return _back(request, t)
    if not u['room']:
        messages.error(request, 'Today\'s Google allowance is used up - '
                       'they will be checked tomorrow morning.')
        return _back(request, t)
    cities = ID.waiting(t).values('city').distinct().count()
    limit = min(n + cities, u['day_left'], u['month_left'], 60)
    with gquota.purpose('now', user=request.user.pk):  # RA10 - who
        used, done = ID.recheck([t], limit)
    left = ID.waiting(t).count()
    messages.success(request, '%d suggestion%s checked on Google%s.' % (
        done, '' if done == 1 else 's',
        ' - %d still to check, tomorrow morning' % left if left else ''))
    return _back(request, t)


@require_POST
@travel_view
def hide(request, trip_id):
    t = _trip(request, trip_id)
    pk = request.POST.get('hide') or request.POST.get('unhide') or ''
    i = get_object_or_404(Idea.objects.filter(trip=t), pk=int(pk)) \
        if pk.isdigit() else None
    if i is None:
        return _back(request, t)
    if request.POST.get('hide') and i.state == '':
        i.state = 'hidden'
    elif request.POST.get('unhide') and i.state == 'hidden':
        i.state = ''
    i.save(update_fields=['state'])
    return _back(request, t)


@require_POST
@travel_view
def also(request, trip_id):
    """RA48 - Add a category: ideas for the categories ticked, in every
    city, and nothing else changed. Back with what you had ticked."""
    t = _trip(request, trip_id)
    keys = [k for k in request.POST.getlist('also') if k in ID.LABEL]
    if not keys:
        messages.error(request, 'Tick a category to add first.')
        return _back(request, t)
    job = ID.begin_also(t, request.user, keys)
    if job is None:
        messages.error(request, 'Those are already in your suggestions.')
        return _back(request, t)
    ID.start(job)
    return _back(request, t, anchor='new')


@require_POST
@travel_view
def more(request, trip_id):
    t = _trip(request, trip_id)
    city = (request.POST.get('more') or '').strip()[:80]
    if not city or not t.ideas.filter(city=city).exists():
        return _back(request, t)
    answers = ID.last_answers(t) or {'interests': list(ID.DEFAULT),
                                     'style': 'mix'}
    job = ID.begin(t, request.user, answers, more=city)
    ID.start(job)
    # TR-14 (Demetri, 17 Nov: "the ones I ticked must remain ticked, even
    # though new ones are added"): back with what was ticked, at the new.
    return _back(request, t, anchor='new')
