from roleplay.models import RolePlaySituation, RoleCard


# One secret patient card per student. Some problems repeat so the language stays simple.
situation, situation_created = RolePlaySituation.objects.update_or_create(
    slug="mystery-patient-health-problems",
    defaults={
        "title": "Mystery Patient: What's Wrong?",
        "summary": (
            "Ask classmates questions. Guess their secret health problems."
        ),
        "student_briefing": (
            "You have a secret health problem. "
            "Talk to a classmate. Ask questions to guess their problems. "
            "Answer questions using your symptoms. "
            "DO NOT SAY YOUR SECRET PROBLEM. "
        ),
        "teacher_notes": (
            "Give each student one private patient card. Allow 12-15 minutes. "
            "Students move around and ask classmates questions. Encourage questions like "
            "'Where does it hurt?', 'Do you have a fever?', 'Does your head hurt?', "
            "'Can you walk?' and 'When did it start?'. "
            "The patient answers with short sentences but cannot say the secret problem. "
            "Focus on body parts, symptoms, and health problems. "
            "Do not require should/shouldn't in this vocabulary activity."
        ),
        "language_target": (
            "Body parts, health problems, symptoms; I have..., My ... hurts, "
            "I feel..., Do you have...?, Does your ... hurt?, Can you...?"
        ),
        "is_active": True,
    },
)


# (secret problem, clue 1, clue 2)
# 24 slots; repeated problems use different clues.
patient_cases = [
    ("headache", "My head hurts.", "I cannot concentrate."),
    ("stomachache", "My stomach hurts.", "I feel sick."),
    ("sore throat", "My throat hurts.", "It hurts when I swallow."),
    ("backache", "My back hurts.", "It is hard to bend down."),
    ("cough", "I cough a lot.", "My throat feels dry."),
    ("fever", "My body feels hot.", "My temperature is high."),
    ("dizziness", "I feel dizzy.", "I need to sit down."),
    ("sprained ankle", "My ankle hurts.", "It is swollen."),
    ("bruise", "I have a purple mark on my arm.", "It hurts when I touch it."),
    ("burn", "My hand is red and hurts.", "I touched a hot pan."),
    ("cut", "My finger is bleeding.", "I hurt it while cooking."),
    ("broken wrist", "My wrist hurts a lot.", "I cannot move my hand well."),
    ("swollen knee", "My knee is bigger than usual.", "Walking hurts."),
    ("cold", "My nose is runny.", "I sneeze a lot."),
    ("flu", "I have a fever.", "My body hurts and I feel very tired."),
    ("toothache", "One tooth hurts.", "Eating is painful."),
    ("insomnia", "I cannot sleep at night.", "I am very tired in class."),
    ("allergy", "My eyes are itchy.", "I sneeze around flowers."),
    ("headache", "My head hurts after studying all night.", "Bright light bothers me."),
    ("stomachache", "My stomach hurts after lunch.", "I feel sick."),
    ("sore throat", "Speaking hurts.", "My throat feels dry."),
    ("backache", "My lower back hurts.", "Sitting for a long time is uncomfortable."),
    ("sprained ankle", "I hurt my ankle playing basketball.", "It is hard to walk."),
    ("fever", "I feel cold, but my body is hot.", "My temperature is high."),
]

created_count = 0
updated_count = 0

for number, (problem, clue_1, clue_2) in enumerate(patient_cases, start=1):
    name = f"Patient {number:02d}"
    _, created = RoleCard.objects.update_or_create(
        situation=situation,
        name=name,
        defaults={
            "character_name": "",
            "public_description": (
                "You are a patient."
            ),
            "private_briefing": (
                f"Clue 1: {clue_1} Clue 2: {clue_2} "
            ),
            "objective": (
                "Ask your classmate questions to guess their secret health problems. "
                "Also answer questions about your own secret problem."
            ),
            "secret_information": problem,
            "useful_language": (
                "What's wrong? Where does it hurt? Does your head/stomach/back hurt? "
                "Do you have a fever or a cough? Can you walk? "
                "I have... "
                "My ... hurts. "
                "I feel... "
            ),
            "copies_available": 1,
            "sort_order": number,
            "is_active": True,
        },
    )
    if created:
        created_count += 1
    else:
        updated_count += 1

print("Mystery Patient seed complete.")
print(f"Situation: {situation.title} ({'created' if situation_created else 'updated'})")
print(f"Roles created: {created_count}")
print(f"Roles updated: {updated_count}")
print(f"Total active role slots: {situation.total_role_slots}")
