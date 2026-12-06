# RA46, 6 Dec 2026 - your own visit length for a thing to do.

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('travel', '0015_city_info'),
    ]

    operations = [
        migrations.AddField(
            model_name='place',
            name='visit_minutes',
            field=models.PositiveSmallIntegerField(blank=True, null=True),
        ),
    ]
