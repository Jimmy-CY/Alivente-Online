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
