from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("fantasy_roles", "0033_partyenrollment_dungeonvote"),
    ]

    operations = [
        migrations.AddField(
            model_name="roomattempt",
            name="resource_snapshot",
            field=models.JSONField(
                blank=True,
                default=dict,
                help_text="Character Life and AP before and after this attempt, for result animations.",
            ),
        ),
    ]
