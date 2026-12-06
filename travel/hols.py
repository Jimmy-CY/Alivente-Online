# -*- coding: utf-8 -*-
"""travel/hols.py - RA46, 6 Dec 2026. Public holidays for Plan my days.

Demetri, 6 Dec: "Do we take public holidays into account when doing the
plan??" - agreed: a built-in holiday calendar (the `holidays` package, no
web calls) says which days are public holidays in a country, and each
place's own facts say what it does on one (closed, open, shorter hours).

Countries come in as the names travel/where.py uses ("Spain", "United
Kingdom"); the calendar wants codes ("ES", "GB"). National holidays only.
"""
import functools
import re

try:                                    # the planner still runs without it
    import holidays as _H
except ImportError:                     # pragma: no cover
    _H = None

ALIAS = {'capeverde': 'CV', 'czechrepublic': 'CZ', 'czechia': 'CZ',
         'uk': 'GB', 'unitedkingdom': 'GB', 'greatbritain': 'GB',
         'england': 'GB', 'scotland': 'GB', 'wales': 'GB', 'usa': 'US',
         'unitedstates': 'US', 'holland': 'NL'}


def _key(name):
    return re.sub(r'[^a-z]', '', (name or '').lower())


@functools.lru_cache(maxsize=1)
def _codes():
    out = dict(ALIAS)
    if _H is None:
        return out
    for code in _H.list_supported_countries():
        try:
            cls = _H.country_holidays(code).__class__
        except Exception:                               # noqa: BLE001
            continue
        out.setdefault(code.lower(), code)
        for c in cls.__mro__:
            if c.__name__.isupper() or c.__name__ == 'HolidayBase':
                continue
            out.setdefault(_key(c.__name__), code)
    return out


def code_of(country):
    """ "Spain" -> "ES"; "" when the calendar does not know it."""
    k = _key(country)
    return _codes().get(k, '') if k else ''


@functools.lru_cache(maxsize=256)
def _year(code, year):
    if _H is None or not code:
        return {}
    try:
        h = _H.country_holidays(code, years=year, language='en_US')
    except Exception:                                   # noqa: BLE001
        try:
            h = _H.country_holidays(code, years=year)
        except Exception:                               # noqa: BLE001
            return {}
    return {d: str(n) for d, n in h.items()}


def holiday(country, day):
    """The public holiday's name in that country on that day, or ''."""
    if not country or day is None:
        return ''
    return _year(code_of(country), day.year).get(day, '')
