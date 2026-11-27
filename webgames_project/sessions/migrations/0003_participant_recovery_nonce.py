import uuid

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("game_sessions", "0002_alter_participant_unique_together_and_more")]

    operations = [
        migrations.AddField(
            model_name="participant",
            name="recovery_nonce",
            field=models.UUIDField(default=uuid.uuid4, editable=False),
        ),
    ]
