from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("fantasy_roles", "0034_roomattempt_resource_snapshot"),
    ]

    operations = [
        migrations.AddField(
            model_name="bossactionlog",
            name="target_outcomes",
            field=models.JSONField(
                blank=True,
                default=list,
                help_text="Per-hero Life and status changes caused by this boss action.",
            ),
        ),
    ]
