"""RB06 - small SVG charts drawn on the server: no chart library, the same
picture on the computer and the phone, and nothing to load."""
from django.utils.html import escape
from django.utils.safestring import mark_safe


SYM = {'EUR': '\u20ac', 'USD': '$', 'GBP': '\u00a3', 'JPY': '\u00a5'}
MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']


def _nice_step(span, n=4):
    """A round step giving about n gridlines over span."""
    import math
    raw = span / n
    mag = 10 ** math.floor(math.log10(raw)) if raw > 0 else 1
    for m in (1, 2, 2.5, 5, 10):
        if m * mag >= raw:
            return m * mag
    return 10 * mag


def _money(v, unit, step):
    """\u20ac1.05m, \u20ac980k, \u20ac3.60 - as short as the step allows."""
    a = abs(v)
    sign = '\u2212' if v < 0 else ''
    if a >= 1e6 and step < 1e5:
        txt = '{:,.0f}k'.format(a / 1e3)                    # \u20ac1,125k - exact at a 25k step
    elif a >= 1e6 or step >= 1e5:
        txt = ('%.2fm' % (a / 1e6)).replace('.00m', 'm').replace('0m', 'm') if step < 1e6 else '%.0fm' % (a / 1e6)
        if txt.endswith('.m'):
            txt = txt.replace('.m', 'm')
    elif a >= 1e3 or step >= 100:
        txt = ('%.0fk' % (a / 1e3)) if (step >= 1000 and step % 1000 == 0) else ('%.1fk' % (a / 1e3)).replace('.0k', 'k')
    elif step >= 1:
        txt = '%.0f' % a
    else:
        txt = '%.2f' % a
    return sign + unit + txt


def _ticks(d0, d1):
    """Dates to label along the bottom: weeks for a month or two, months for
    a year, quarters for up to three years, years beyond."""
    import datetime as dt
    days = (d1 - d0).days
    out = []
    if days <= 70:
        d = d0 + dt.timedelta(days=(7 - d0.weekday()) % 7)
        while d <= d1:
            out.append((d, '%d %s' % (d.day, MON[d.month - 1])))
            d += dt.timedelta(days=7 * max(1, days // 50))
        return out
    if days <= 1100:
        every = 1 if days <= 400 else 3
        y, m = d0.year, d0.month + 1
        while True:
            if m > 12:
                y, m = y + 1, m - 12
            d = dt.date(y, m, 1)
            if d > d1:
                break
            if (m - 1) % every == 0:
                out.append((d, ('%s %s' % (MON[m - 1], str(y)[2:])) if (m == 1 or every > 1) else MON[m - 1]))
            m += 1
        return out
    step = 1 if days <= 3700 else 2
    for y in range(d0.year + 1, d1.year + 1):
        if (y - d0.year) % step == 0:
            out.append((dt.date(y, 1, 1), str(y)))
    return out


def line(points, second=None, marks=(), width=600, height=180, colour='currentColor',
         second_label='', label='', unit='EUR'):
    """points: [(date, value)]. second: a dashed line on the same scale.
    marks: [(date, 'buy'|'sell')] drawn on the first line. RB07: values up
    the side (gridlines at round steps) and dates along the bottom; the
    picture keeps its proportions, so the lettering is never stretched."""
    pts = [(d, float(v)) for d, v in points if v is not None]
    if len(pts) < 2:
        return mark_safe('')
    sec = [(d, float(v)) for d, v in (second or []) if v is not None]
    vals = [v for _, v in pts] + [v for _, v in sec]
    lo, hi = min(vals), max(vals)
    if hi == lo:
        hi, lo = hi + 1, lo - 1
    step = _nice_step(hi - lo)
    import math
    lo = math.floor(lo / step) * step
    hi = math.ceil(hi / step) * step
    if hi == lo:
        hi = lo + step
    sym = SYM.get(unit, (unit + ' ') if unit else '')
    d0, d1 = pts[0][0], pts[-1][0]
    span = max((d1 - d0).days, 1)
    W, H = width, height
    L, R, T, B = 52, 8, 8, 22                     # room for the values and the dates

    def x(d):
        return round(L + (d - d0).days / span * (W - L - R), 1)

    def y(v):
        return round(T + (hi - v) / (hi - lo) * (H - T - B), 1)

    out = ['<svg class="inv-chart" viewBox="0 0 %d %d" width="100%%" role="img" aria-label="%s">'
           % (W, H, escape(label or 'Chart'))]
    g = lo
    while g <= hi + step / 2:
        gy = y(g)
        out.append('<line x1="%d" x2="%d" y1="%s" y2="%s" class="grid"/>' % (L, W - R, gy, gy))
        out.append('<text x="%d" y="%s" font-size="10.5" class="ax" text-anchor="end" dominant-baseline="middle">%s</text>'
                   % (L - 6, gy, escape(_money(g, sym, step))))
        g += step
    ticks = _ticks(d0, d1)
    room = max(1, int((W - L - R) / 46))              # a label needs about 46 units
    if len(ticks) > room:                             # thin them evenly on a narrow chart
        k = -(-len(ticks) // room)
        ticks = ticks[::k]
    for d, t in ticks:
        tx = x(d)
        if tx < L + 8 or tx > W - R - 8:
            continue
        out.append('<line x1="%s" x2="%s" y1="%d" y2="%d" class="tick"/>' % (tx, tx, H - B, H - B + 4))
        out.append('<text x="%s" y="%d" font-size="10.5" class="ax" text-anchor="middle">%s</text>'
                   % (tx, H - 5, escape(t)))
    poly = ' '.join('%s,%s' % (x(d), y(v)) for d, v in pts)
    area = '%s,%s %s %s,%s' % (x(pts[0][0]), H - B, poly, x(pts[-1][0]), H - B)
    out.append('<polygon points="%s" fill="%s" opacity=".10"/>' % (area, colour))
    if len(sec) >= 2:
        out.append('<polyline points="%s" fill="none" class="ln-2" stroke-width="2" stroke-dasharray="5 4"/>'
                   % ' '.join('%s,%s' % (x(d), y(v)) for d, v in sec))
    out.append('<polyline points="%s" fill="none" stroke="%s" stroke-width="2.2" stroke-linejoin="round"/>'
               % (poly, colour))
    import bisect
    dates = [d for d, _ in pts]
    for d, kind in marks:
        if d < d0 or d > d1:
            continue
        i = min(max(bisect.bisect_left(dates, d), 0), len(pts) - 1)
        cx, cy = x(d), y(pts[i][1])
        if kind == 'buy':
            out.append('<path class="mk-buy" d="M%s %s l6 10 h-12 z"><title>Buy %s</title></path>'
                       % (cx, cy + 4, d.strftime('%d %b %Y')))
        else:
            out.append('<path class="mk-sell" d="M%s %s l6 -10 h-12 z"><title>Sell %s</title></path>'
                       % (cx, cy - 4, d.strftime('%d %b %Y')))
    out.append('</svg>')
    return mark_safe(''.join(out))


def bars(values, labels, height=120, colour='currentColor', tips=None, width=30):
    """Bars with a letter (month) or year under each. RB07.3: `tips` - one
    text per bar (lines split by \\n) - shown, with investments/_bartip.html on
    the page, in a box under the chart on hover or tap.
    `width` - the room per bar (wider on the computer)."""
    vals = [float(v) for v in values]
    top = max(vals) or 1
    n = len(vals)
    W = n * width
    bw = round(width * 0.73)
    # RB09 - never blown up past its drawn size (a few wide bars looked huge)
    out = ['<svg class="inv-bars" viewBox="0 0 %d %d" width="100%%" height="%d" style="max-width: %dpx" role="img" aria-label="Dividends by month">'
           % (W, height + 16, height + 16, int(W * 1.25))]
    for i, v in enumerate(vals):
        h = round(v / top * (height - 4), 1)
        tip = tips[i] if tips else labels[i]
        if tips:     # the whole column answers the pointer, even a short bar
            out.append('<rect class="hit" x="%d" y="0" width="%d" height="%d" fill="transparent" data-tip="%s"></rect>'
                       % (i * width, width, height, escape(tip)))
        out.append('<rect x="%d" y="%s" width="%d" height="%s" rx="3" fill="%s"%s>%s</rect>'
                   % (i * width + (width - bw) // 2, height - h, bw, h, colour,
                      (' data-tip="%s"' % escape(tip)) if tips else '',
                      '' if tips else '<title>%s</title>' % escape(tip)))
        lab = labels[i] if labels[i].isdigit() else labels[i][:1]      # a year whole, a month by its letter
        if lab.isdigit() and len(labels) > 8:
            lab = "'" + lab[2:]
        out.append('<text x="%d" y="%d" font-size="10" class="ax" text-anchor="middle">%s</text>'
                   % (i * width + width // 2, height + 13, escape(lab)))
    out.append('</svg>')
    return mark_safe(''.join(out))


SLICES = 8          # the house palette has eight series colours (--alv-series-1..8)


def pie_groups(rows):
    """RB07.6 - [(name, value, %)] largest first -> the slices: the first
    SLICES-1 as they are and, when there are more, the rest as one "Other".
    Returns [(name, value, %, colour no., [names])]."""
    rows = list(rows)
    if len(rows) <= SLICES:
        return [(n, v, p, i + 1, [n]) for i, (n, v, p) in enumerate(rows)]
    keep, rest = rows[:SLICES - 1], rows[SLICES - 1:]
    out = [(n, v, p, i + 1, [n]) for i, (n, v, p) in enumerate(keep)]
    out.append(('Other (%d)' % len(rest), sum(v for _, v, _ in rest), sum(p for _, _, p in rest),
                SLICES, [n for n, _, _ in rest]))
    return out


def pie(slices, money, size=180):
    """RB07.6 - a donut of pie_groups() slices; each carries data-tip (name,
    %, value; for Other the shares in it) for the hover / tap box."""
    import math
    r, ri, c = size / 2 - 2, size / 2 - 2 - 30, size / 2
    total = sum(float(s[2]) for s in slices) or 1
    out = ['<svg class="inv-bars inv-pie" viewBox="0 0 %d %d" width="%d" height="%d" role="img" aria-label="Pie chart">'
           % (size, size, size, size)]
    a = -math.pi / 2
    for name, value, pct, colour, names in slices:
        tip = '%s\n%.1f%% %s' % (name, float(pct), money(value))
        if len(names) > 1:
            tip += '\n' + ', '.join(names)
        frac = float(pct) / total
        if frac <= 0:
            continue
        fill = 'var(--alv-series-%d)' % colour
        if frac >= 0.9999:            # one slice: a full ring
            out.append('<circle cx="%s" cy="%s" r="%s" fill="none" stroke="%s" stroke-width="30" data-tip="%s"></circle>'
                       % (c, c, (r + ri) / 2, fill, escape(tip)))
            break
        b = a + frac * 2 * math.pi
        big = 1 if b - a > math.pi else 0
        p = lambda rad, ang: (c + rad * math.cos(ang), c + rad * math.sin(ang))
        x1, y1 = p(r, a); x2, y2 = p(r, b); x3, y3 = p(ri, b); x4, y4 = p(ri, a)
        out.append('<path d="M%.2f %.2f A%.2f %.2f 0 %d 1 %.2f %.2f L%.2f %.2f A%.2f %.2f 0 %d 0 %.2f %.2f Z" '
                   'fill="%s" stroke="var(--alv-paper)" stroke-width="1.5" data-tip="%s"></path>'
                   % (x1, y1, r, r, big, x2, y2, x3, y3, ri, ri, big, x4, y4, fill, escape(tip)))
        a = b
    out.append('</svg>')
    return mark_safe(''.join(out))


def compare(lines, width=640, height=220, label='Against the market', end_labels=True):
    """RB09 - several lines from 100 on one scale: [(label, series no.,
    [(date, index)])]. Up the side: % change from the start; along the
    bottom: dates; each line ends in a dot with its label and its %.
    Colours: the house series tokens (--alv-series-N) on the computer; the
    phone sets the same names in its own style."""
    lines = [(lb, n, [(d, float(v)) for d, v in pts]) for lb, n, pts in lines if len(pts) >= 2]
    if not lines:
        return mark_safe('')
    import math
    vals = [v for _, _, pts in lines for _, v in pts]
    lo, hi = min(vals + [100.0]), max(vals + [100.0])
    if hi == lo:
        hi, lo = hi + 1, lo - 1
    step = _nice_step(hi - lo)
    lo = math.floor(lo / step) * step
    hi = math.ceil(hi / step) * step
    d0 = min(pts[0][0] for _, _, pts in lines)
    d1 = max(pts[-1][0] for _, _, pts in lines)
    span = max((d1 - d0).days, 1)
    W, H = width, height
    L, R, T, B = 46, (112 if end_labels else 12), 10, 22   # room on the right for the line labels

    def x(d):
        return round(L + (d - d0).days / span * (W - L - R), 1)

    def y(v):
        return round(T + (hi - v) / (hi - lo) * (H - T - B), 1)

    out = ['<svg class="inv-chart inv-compare" viewBox="0 0 %d %d" width="100%%" role="img" aria-label="%s">'
           % (W, H, escape(label))]
    g = lo
    while g <= hi + step / 2:
        gy = y(g)
        out.append('<line x1="%d" x2="%d" y1="%s" y2="%s" class="grid%s"/>' % (L, W - R, gy, gy, ' zero' if abs(g - 100) < 1e-9 else ''))
        pct = g - 100
        txt = ('0%' if abs(pct) < 1e-9 else ('%+.0f%%' % pct).replace('-', '\u2212'))
        out.append('<text x="%d" y="%s" font-size="10.5" class="ax" text-anchor="end" dominant-baseline="middle">%s</text>'
                   % (L - 6, gy, txt))
        g += step
    ticks = _ticks(d0, d1)
    room = max(1, int((W - L - R) / 46))
    if len(ticks) > room:
        k = -(-len(ticks) // room)
        ticks = ticks[::k]
    for d, t in ticks:
        tx = x(d)
        if tx < L + 8 or tx > W - R - 8:
            continue
        out.append('<line x1="%s" x2="%s" y1="%d" y2="%d" class="tick"/>' % (tx, tx, H - B, H - B + 4))
        out.append('<text x="%s" y="%d" font-size="10.5" class="ax" text-anchor="middle">%s</text>'
                   % (tx, H - 5, escape(t)))
    ends = []
    for lb, n, pts in reversed(lines):            # yours drawn last, on top
        poly = ' '.join('%s,%s' % (x(d), y(v)) for d, v in pts)
        w = 2.6 if n == 1 else 1.8
        out.append('<polyline points="%s" fill="none" stroke="var(--alv-series-%d)" stroke-width="%s" '
                   'stroke-linejoin="round"/>' % (poly, n, w))
        ex, ey = x(pts[-1][0]), y(pts[-1][1])
        out.append('<circle cx="%s" cy="%s" r="3.2" fill="var(--alv-series-%d)"/>' % (ex, ey, n))
        ends.append([ey, lb, n, pts[-1][1] - 100, ex])
    ends.sort()                                   # labels kept apart, top to bottom
    for i in range(1, len(ends)):
        if ends[i][0] - ends[i - 1][0] < 13:
            ends[i][0] = ends[i - 1][0] + 13
    for ey, lb, n, pct, ex in (ends if end_labels else []):
        txt = '%s %s' % (lb, ('%+.1f%%' % pct).replace('-', '\u2212'))
        out.append('<text x="%s" y="%s" font-size="11" font-weight="%s" fill="var(--alv-series-%d)" '
                   'dominant-baseline="middle">%s</text>' % (W - R + 8, ey, 700 if n == 1 else 600, n, escape(txt)))
    out.append('</svg>')
    return mark_safe(''.join(out))
