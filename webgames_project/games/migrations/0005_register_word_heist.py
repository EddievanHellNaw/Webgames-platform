from django.db import migrations


def register(apps, schema_editor):
    apps.get_model("games", "GameTemplate").objects.using(schema_editor.connection.alias).get_or_create(
        code="WORD_HEIST",
        defaults={
            "title": "Word Heist",
            "description": "Crack the Code of Words. Outwit a rival crew with vocabulary and capture three crowns.",
        },
    )


class Migration(migrations.Migration):
    dependencies = [("games", "0004_alter_gametemplate_code")]
    operations = [migrations.RunPython(register, migrations.RunPython.noop)]
