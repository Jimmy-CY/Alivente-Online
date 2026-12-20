"""{% alivente_phone %} - RA90, 20 Dec 2026. The one place to put Alivente on
a phone (Demetri, 20 Dec: "remove the Phone App button from each module...
something more centralised? What about within a user's profile?"): a card
on My Profile with the code to scan, the steps, and the parts this person
will find inside."""
from django import template
from django.template.loader import render_to_string

from hub import parts as P

register = template.Library()


@register.simple_tag(takes_context=True)
def alivente_phone(context):
    request = context.get('request')
    if request is None or not request.user.is_authenticated:
        return ''
    from travel.barcodes import svg
    return render_to_string('hub/_phone_card.html', {
        'qr': svg(request.build_absolute_uri('/app/'), 'qr',
                  'Scan to open Alivente on your phone'),
        'parts': P.parts_for(request.user),
        # RA91 - how many phones have notifications on
        'phones': request.user.app_devices.count(),
    }, request=request)
