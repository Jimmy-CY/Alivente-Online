"""Study Planner - RA87, 19 Dec 2026. {% sp_cheer %}: the celebration kept
for this page (when a tick came without the page's script), shown once."""
import json

from django import template
from django.utils.safestring import mark_safe

register = template.Library()


@register.simple_tag(takes_context=True)
def sp_cheer(context):
    request = context.get('request')
    if request is None or not hasattr(request, 'session'):
        return ''
    c = request.session.pop('sp_cheer', None)
    if not c:
        return ''
    # json.dumps, then the three characters that could end a <script>.
    data = json.dumps(c).replace('<', '\\u003c').replace(
        '>', '\\u003e').replace('&', '\\u0026')
    return mark_safe('<script type="application/json" id="sp-cheer-data">'
                     '%s</script>' % data)
