"""RB06 - small SVG charts drawn on the server: no chart library, the same
picture on the computer and the phone, and nothing to load."""
from django.utils.html import escape
from django.utils.safestring import mark_safe


def line(points, second=None, marks=(), width=600, height=180, colour='currentColor',
         second_label='', label=''):
    """points: [(date, value)]. second: a dashed line on the same scale.
    marks: [(date, 'buy'|'sell')] drawn on the first line."""
    pts = [(d, float(v)) for d, v in points if v is not None]
    if len(pts) < 2:
        return mark_safe('')
    sec = [(d, float(v)) for d, v in (second or []) if v is not None]
    vals = [v for _, v in pts] + [v for _, v in sec]
    lo, hi = min(vals), max(vals)
    if hi == lo:
        hi, lo = hi + 1, lo - 1
    pad = (hi - lo) * 0.08
    lo, hi = lo - pad, hi + pad
    d0, d1 = pts[0][0], pts[-1][0]
    span = max((d1 - d0).days, 1)
    W, H, L, B = width, height, 4, 18                  # B: room for the dates

    def x(d):
        return round(L + (d - d0).days / span * (W - 2 * L), 1)

    def y(v):
        return round(4 + (hi - v) / (hi - lo) * (H - B - 8), 1)

    poly = ' '.join('%s,%s' % (x(d), y(v)) for d, v in pts)
    area = '%s,%s %s %s,%s' % (x(pts[0][0]), H - B, poly, x(pts[-1][0]), H - B)
    out = ['<svg class="inv-chart" viewBox="0 0 %d %d" preserveAspectRatio="none" width="100%%" height="%d" '
           'role="img" aria-label="%s">' % (W, H, H, escape(label or 'Chart'))]
    out.append('<polygon points="%s" fill="%s" opacity=".10"/>' % (area, colour))
    if len(sec) >= 2:
        out.append('<polyline points="%s" fill="none" class="ln-2" stroke-width="2" stroke-dasharray="5 4" '
                   'vector-effect="non-scaling-stroke"/>' % ' '.join('%s,%s' % (x(d), y(v)) for d, v in sec))
    out.append('<polyline points="%s" fill="none" stroke="%s" stroke-width="2.4" stroke-linejoin="round" '
               'vector-effect="non-scaling-stroke"/>' % (poly, colour))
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
    fmt = lambda d: '%d %s' % (d.day, d.strftime('%b %Y'))   # no %-d (Windows)
    out.append('<text x="%s" y="%d" font-size="11" class="ax">%s</text>' % (L, H - 4, fmt(d0)))
    out.append('<text x="%s" y="%d" font-size="11" class="ax" text-anchor="end">%s</text>' % (W - L, H - 4, fmt(d1)))
    out.append('</svg>')
    return mark_safe(''.join(out))


def bars(values, labels, height=120, colour='currentColor'):
    vals = [float(v) for v in values]
    top = max(vals) or 1
    n = len(vals)
    W = n * 30
    out = ['<svg class="inv-bars" viewBox="0 0 %d %d" width="100%%" height="%d" role="img" aria-label="Dividends by month">'
           % (W, height + 16, height + 16)]
    for i, v in enumerate(vals):
        h = round(v / top * (height - 4), 1)
        out.append('<rect x="%d" y="%s" width="22" height="%s" rx="3" fill="%s"><title>%s</title></rect>'
                   % (i * 30 + 4, height - h, h, colour, escape(labels[i])))
        out.append('<text x="%d" y="%d" font-size="10" class="ax" text-anchor="middle">%s</text>'
                   % (i * 30 + 15, height + 13, escape(labels[i][:1])))
    out.append('</svg>')
    return mark_safe(''.join(out))
