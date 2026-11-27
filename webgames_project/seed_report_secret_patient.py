from roleplay.models import (
    RolePlaySituation,
    RolePlayRecordTemplate,
    RolePlayRecordField,
)


# Run seed_mystery_patient.py first.
situation = RolePlaySituation.objects.get(
    slug="mystery-patient-health-problems"
)


template, created = RolePlayRecordTemplate.objects.update_or_create(
    situation=situation,
    title="Mystery Patient Report",
    defaults={
        "instructions": (
            "Report one health problem you guessed. "
            "Write your classmate's name, the problem, and two clues."
        ),
        "applies_to_all_roles": True,
        "is_required": True,
        "allow_multiple": False,
        "sort_order": 1,
    },
)

# Rebuild fields so rerunning the seed gives the same form.
template.fields.all().delete()

RolePlayRecordField.objects.create(
    template=template,
    label="Classmate's name",
    field_type=RolePlayRecordField.FieldType.SHORT_TEXT,
    help_text="Who did you talk to?",
    placeholder="I talked to...",
    required=True,
    sort_order=1,
)

RolePlayRecordField.objects.create(
    template=template,
    label="Health problem I guessed",
    field_type=RolePlayRecordField.FieldType.SHORT_TEXT,
    help_text="What was your classmate's secret health problem?",
    placeholder="A headache",
    required=True,
    sort_order=2,
)

RolePlayRecordField.objects.create(
    template=template,
    label="Two clues",
    field_type=RolePlayRecordField.FieldType.LONG_TEXT,
    help_text="Write two symptoms or clues you learned.",
    placeholder="Their head hurts. They feel tired.",
    required=True,
    sort_order=3,
)

print("Mystery Patient report created.")
print(f"Situation: {situation.title}")
print(f"Fields: {template.fields.count()}")
