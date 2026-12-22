# RB08.1, 22 Dec 2026 - time a workout was closed before it was continued.

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("wellness", "0015_session_minutes"),
    ]

    operations = [
        migrations.AddField(
            model_name="workoutsession",
            name="paused_seconds",
            field=models.PositiveIntegerField(default=0),
        ),
    ]
