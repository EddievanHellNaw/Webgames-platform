from django.db import migrations


def register(apps, schema_editor):
    apps.get_model("games", "GameTemplate").objects.using(schema_editor.connection.alias).get_or_create(
        code="RISE_AND_ROLL",
        defaults={
            "title": "Rise & Roll",
            "description": "Climb the Trail. Roll, answer, and review language challenges with your team.",
        },
    )


class Migration(migrations.Migration):
    dependencies = [("games", "0002_alter_gametemplate_code")]
    operations = [migrations.RunPython(register, migrations.RunPython.noop)]
