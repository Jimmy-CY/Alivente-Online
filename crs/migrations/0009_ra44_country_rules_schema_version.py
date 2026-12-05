# RA44, 4 Dec 2026 - each authority's own rules on the country, and the
# schema each submission was generated in. Submissions that already have
# XML files were all generated in v2.0, so they are marked "2.0".

from django.db import migrations, models


def mark_existing_v2(apps, schema_editor):
    Submission = apps.get_model("crs", "Submission")
    (Submission.objects.filter(xml_files__isnull=False)
     .distinct().update(schema_version="2.0"))


class Migration(migrations.Migration):

    dependencies = [
        ("crs", "0008_submission_is_nil_return"),
    ]

    operations = [
        migrations.AlterField(
            model_name="countryconfiguration",
            name="oecd_version",
            field=models.CharField(default="3.0", help_text="OECD CRS XML schema version for submissions to this country.", max_length=10),
        ),
        migrations.AddField(
            model_name="countryconfiguration",
            name="amount_decimals",
            field=models.PositiveSmallIntegerField(choices=[(2, "2 decimals (OECD standard)"), (0, "Whole units")], default=2, help_text="Decimals written in amounts (balances and payments) in a v3.0 file. The OECD standard is 2."),
        ),
        migrations.AddField(
            model_name="countryconfiguration",
            name="one_upload_per_year",
            field=models.BooleanField(default=False, help_text="The authority accepts only one upload per year (e.g. Mauritius) - a reminder is shown before the XML is generated."),
        ),
        migrations.AddField(
            model_name="countryconfiguration",
            name="deadline_month",
            field=models.PositiveSmallIntegerField(blank=True, null=True, help_text="Month of the reporting deadline (1-12), in the year after the reporting year. Leave empty if not confirmed."),
        ),
        migrations.AddField(
            model_name="countryconfiguration",
            name="deadline_day",
            field=models.PositiveSmallIntegerField(blank=True, null=True, help_text="Day of the reporting deadline."),
        ),
        migrations.AddField(
            model_name="countryconfiguration",
            name="authority_notes",
            field=models.TextField(blank=True, default="", help_text="The authority's own rules worth remembering (file layout, portal, references). Shown on the submission page."),
        ),
        migrations.AddField(
            model_name="submission",
            name="schema_version",
            field=models.CharField(blank=True, default="", help_text="CRS XML Schema the generated files are written in.", max_length=10),
        ),
        migrations.RunPython(mark_existing_v2, migrations.RunPython.noop),
    ]
