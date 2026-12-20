"""hub/models.py - RA91, 20 Dec 2026. One phone's notifications.

A phone that allowed notifications in the one Alivente app. Its single push
address (from the app's service worker, scope /) serves every part; which
parts may use it is chosen on the phone (parts_off), so one phone can have
only Study while another has everything (Demetri, 20 Dec: "What if I had
all three modules, but only wanted to be notified from the Study App? This
must be possible.").

Shaped like wellness.PushDevice, so wellness/push.py sends to it unchanged.
"""
from django.conf import settings
from django.db import models


class AppDevice(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL,
                             on_delete=models.CASCADE,
                             related_name='app_devices')
    # MySQL indexes at most 255 characters of a unique column: uniqueness
    # is on the endpoint's SHA-256 (as Wellness and Study do).
    endpoint = models.TextField()
    endpoint_hash = models.CharField(max_length=64, unique=True)
    p256dh = models.CharField(max_length=255)
    auth = models.CharField(max_length=64)
    label = models.CharField(max_length=80, blank=True)
    # The parts switched OFF on this phone ('study', 'wellness', ...): a
    # part added later starts on.
    parts_off = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_ok_at = models.DateTimeField(null=True, blank=True)
    failures = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return 'Alivente app on %s' % (self.label or 'a phone')

    def wants(self, part):
        return part not in (self.parts_off or [])


class SantaWish(models.Model):
    """RA95, 20 Dec 2026 - a Secret Santa wish list, written on the phone
    (design canvas: Celebrations - Secret Santa, approved by Demetri).

    One per person in one Secret Santa. Seen only by that person (who
    signs in with the same email as their place in it) and by whoever
    drew them - never by the organiser unless they are one of those two.
    """
    person = models.OneToOneField('pages.SantaPerson', on_delete=models.CASCADE,
                                  related_name='wish')
    text = models.TextField(max_length=600, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'hub_santa_wishes'

    def __str__(self):
        return 'Wish list of %s' % self.person


class ShopTick(models.Model):
    """RA97, 20 Dec 2026 - one line of a week's shopping list ticked off in
    the shop (design canvas: Recipes - shopping list, "ticked off in the
    shop and shared between phones"). It belongs to the meal plan and the
    week, not to the phone or the person, so whoever shops from the same
    plan sees the same ticks. The key is the item and its amount: if the
    plan changes the amount, it is a new line to buy."""
    calendar = models.ForeignKey('pages.MealCalendar', on_delete=models.CASCADE,
                                 related_name='+')
    week = models.DateField()
    key = models.CharField(max_length=200)
    by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
                           null=True, blank=True, related_name='+')
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'hub_shop_ticks'
        unique_together = [('calendar', 'week', 'key')]
