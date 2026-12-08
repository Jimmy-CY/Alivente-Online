# RA60, 8 Dec 2026 - the DAC8-only address parts (RA59, 0010) become the FI's
# address parts for every module: renamed (their values are kept), and a
# field for the rest of the address (building name, office, floor).
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("crs", "0010_reportingfi_dac8_address"),
    ]

    operations = [
        migrations.RenameField("reportingfi", "dac8_street", "addr_street"),
        migrations.RenameField("reportingfi", "dac8_building", "addr_building"),
        migrations.RenameField("reportingfi", "dac8_postcode", "addr_postcode"),
        migrations.RenameField("reportingfi", "dac8_city", "addr_city"),
        migrations.AlterField("reportingfi", "addr_street",
                              models.CharField(blank=True, default="", help_text="Street.", max_length=200)),
        migrations.AlterField("reportingfi", "addr_building",
                              models.CharField(blank=True, default="", help_text="Building number.", max_length=50)),
        migrations.AlterField("reportingfi", "addr_postcode",
                              models.CharField(blank=True, default="", help_text="Post code.", max_length=20)),
        migrations.AlterField("reportingfi", "addr_city",
                              models.CharField(blank=True, default="", help_text="Town or city.", max_length=100)),
        migrations.AddField("reportingfi", "addr_more",
                            models.CharField(blank=True, default="", max_length=300,
                                             help_text="Anything else: building name, office, floor, P.O. Box.")),
    ]
