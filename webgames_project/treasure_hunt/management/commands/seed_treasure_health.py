"""A1 English version of the Health Discovery Museum.

Copy to treasure_hunt/management/commands/seed_treasure_health.py
Run: python manage.py seed_treasure_health
Use --force ONLY after backing up the database if reports already exist.
Career Gallery is not changed. Question codes and case slugs stay the same.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from treasure_hunt.models import Exhibition, Exhibit, ReportQuestion, TreasureHuntReport

CASES = [{'slug': 'case-01-screen-time',
  'title': 'Case 01 · The Phone',
  'symptoms': 'Her head hurts.\nThe light hurts her eyes.',
  'context': 'She looked at her phone for a long time.',
  'ideas': 'Take a break\nDrink water\nGet some rest',
  'answer': 'headache'},
 {'slug': 'case-02-fast-lunch',
  'title': 'Case 02 · Big Lunch',
  'symptoms': 'His belly hurts.\nHe does not feel well.',
  'context': 'He ate a big lunch very fast.',
  'ideas': 'Get some rest\nDrink water slowly\nSee a doctor if the pain is very bad',
  'answer': 'stomachache'},
 {'slug': 'case-03-scratchy-voice',
  'title': 'Case 03 · Talking All Day',
  'symptoms': 'Her throat hurts.\nIt hurts when she talks.',
  'context': 'She talked a lot at school today.',
  'ideas': 'Drink water\nTalk less\nSee a doctor if she cannot breathe well',
  'answer': 'sore throat'},
 {'slug': 'case-04-heavy-backpack',
  'title': 'Case 04 · Heavy Bag',
  'symptoms': 'His back hurts.\nIt hurts when he moves.',
  'context': 'He carried a heavy school bag all day.',
  'ideas': 'Rest his back\nDo not carry heavy bags\nSee a doctor if the pain is very bad',
  'answer': 'backache'},
 {'slug': 'case-05-coughing-class',
  'title': 'Case 05 · In Class',
  'symptoms': 'He coughs a lot.\nIt is hard to talk.',
  'context': 'He is coughing in class today.',
  'ideas': 'Drink water\nGet some rest\nSee a doctor if he cannot breathe well',
  'answer': 'cough'},
 {'slug': 'case-06-feeling-hot',
  'title': 'Case 06 · Feeling Hot',
  'symptoms': 'His face is hot.\nHe has a high temperature.',
  'context': 'He feels very tired today.',
  'ideas': 'Use a thermometer\nDrink water\nGet some rest',
  'answer': 'fever'},
 {'slug': 'case-07-spinning-room',
  'title': 'Case 07 · Standing Up',
  'symptoms': 'She feels like she may fall.\nShe cannot stand well.',
  'context': 'She stood up very fast.',
  'ideas': 'Sit down\nDrink some water\nAsk for help if she still feels bad',
  'answer': 'dizziness'},
 {'slug': 'case-08-running-accident',
  'title': 'Case 08 · Running',
  'symptoms': 'Her ankle hurts.\nShe cannot walk well.',
  'context': 'She hurt her ankle when she ran.',
  'ideas': 'Rest her ankle\nUse an ice pack with a towel\nSee a doctor if she cannot walk',
  'answer': 'sprained ankle'},
 {'slug': 'case-09-purple-mark',
  'title': 'Case 09 · The Desk',
  'symptoms': 'She has a purple mark on her knee.\nHer knee hurts.',
  'context': 'She hit her knee on a desk.',
  'ideas': 'Use an ice pack with a towel\nRest her knee',
  'answer': 'bruise'},
 {'slug': 'case-10-hot-tray',
  'title': 'Case 10 · Hot Tray',
  'symptoms': 'His hand is red.\nHis hand hurts.',
  'context': 'He touched a very hot tray.',
  'ideas': 'Use cool running water, not ice\nSee a doctor for a bad burn',
  'answer': 'burn'},
 {'slug': 'case-11-paper-accident',
  'title': 'Case 11 · A Box',
  'symptoms': 'His finger hurts.\nThere is a little blood.',
  'context': 'He hurt his finger when he opened a box.',
  'ideas': 'Wash the small cut with water\n'
           'Use a clean bandage\n'
           'Get help if the blood does not stop',
  'answer': 'cut'},
 {'slug': 'case-12-playground-fall',
  'title': 'Case 12 · A Fall',
  'symptoms': 'His wrist hurts a lot.\nHe cannot move it well.',
  'context': 'He fell on his hand during a game.',
  'ideas': 'Do not move his wrist\nSee a doctor now',
  'answer': 'broken wrist (suspected)'},
 {'slug': 'case-13-soccer-knee',
  'title': 'Case 13 · Soccer Day',
  'symptoms': 'His knee is big and hurts.\nHe cannot walk well.',
  'context': 'He hurt his knee playing soccer.',
  'ideas': 'Rest his knee\nUse an ice pack with a towel\nSee a doctor if he cannot walk',
  'answer': 'swollen knee'},
 {'slug': 'case-14-runny-nose',
  'title': 'Case 14 · Runny Nose',
  'symptoms': 'He sneezes a lot.\nHe has a runny nose.',
  'context': 'His friends are sick, too.',
  'ideas': 'Drink water\nGet some rest\nUse a tissue',
  'answer': 'cold'},
 {'slug': 'case-15-very-sick-day',
  'title': 'Case 15 · Sick Day',
  'symptoms': 'He is very tired.\nHe has a fever and a cough.',
  'context': 'He feels sick and stays in bed today.',
  'ideas': 'Drink water\nGet some rest\nSee a doctor if he feels very bad',
  'answer': 'flu (flu-like symptoms)'},
 {'slug': 'case-16-painful-tooth',
  'title': 'Case 16 · Eating Lunch',
  'symptoms': 'His tooth hurts.\nIt hurts when he eats.',
  'context': 'His tooth hurts every day.',
  'ideas': 'Make a dentist appointment\nEat soft food',
  'answer': 'toothache'},
 {'slug': 'case-17-late-night-studying',
  'title': 'Case 17 · Late Night',
  'symptoms': 'He cannot sleep at night.\nHe is tired in class.',
  'context': 'He studies very late every night.',
  'ideas': 'Go to bed early\nDo not use his phone before bed\nGet some rest',
  'answer': 'insomnia / difficulty sleeping'},
 {'slug': 'case-18-flower-garden',
  'title': 'Case 18 · Flowers',
  'symptoms': 'She sneezes near flowers.\nHer eyes are red.',
  'context': 'She feels bad when she is in the garden.',
  'ideas': 'Stay away from flowers\nAsk a doctor for help\nGet help now if she cannot breathe',
  'answer': 'allergy'},
 {'slug': 'case-19-exam-night',
  'title': 'Case 19 · Exam Day',
  'symptoms': 'His head hurts.\nHe feels tired.',
  'context': 'He studied late for a test.',
  'ideas': 'Get some rest\nDrink water\nTake a break',
  'answer': 'headache'},
 {'slug': 'case-20-too-much-snack-food',
  'title': 'Case 20 · Too Many Snacks',
  'symptoms': 'His belly hurts.\nHe feels sick after eating.',
  'context': 'He ate too many snacks.',
  'ideas': 'Get some rest\nDrink water slowly\nEat healthy food later',
  'answer': 'stomachache'}]

QUESTIONS = [('two_headaches',
  1,
  'Find TWO students with a headache. What should they do? Write TWO sentences with SHOULD.',
  'He should ... / She should ...'),
 ('two_stomachaches',
  2,
  'Find TWO students with a stomachache. What do they need to do? Write TWO sentences with '
  'NEED TO.',
  'He needs to ... / He needs to ...'),
 ('throat_and_cough',
  3,
  'Find a student with a sore throat and a student with a cough. Write TWO sentences with '
  'SHOULD.',
  'She should ... / He should ...'),
 ('back_and_sleep',
  4,
  'Find the backache case and the student who cannot sleep. Give advice. Use SHOULD and NEED '
  'TO.',
  'He should ... / He needs to ...'),
 ('fever_and_flu',
  5,
  'Find the fever and flu cases. Give advice. Use SHOULD and HAVE TO.',
  'He should ... / He has to ...'),
 ('dizzy_and_cold',
  6,
  'Find the dizzy student and the student with a cold. What do they need to do? Write TWO '
  'sentences.',
  'She needs to ... / He needs to ...'),
 ('ankle_and_knee',
  7,
  'Find a student with a sprained ankle and a student with a swollen knee. Use SHOULD and '
  'NEED TO.',
  'She should ... / He needs to ...'),
 ('bruise_and_cut',
  8,
  'Find a bruise and a cut. Who needs a bandage? Who needs an ice pack? Use SHOULD.',
  'He should ... / She should ...'),
 ('burn_and_wrist',
  9,
  'Find the burn and broken wrist cases. What do they have to do? Write TWO sentences with '
  'HAVE TO.',
  'He has to ... / He has to ...'),
 ('tooth_and_allergy',
  10,
  'Find a student with a toothache and a student with an allergy. Use SHOULD and NEED TO.',
  'He should ... / She needs to ...')]


class Command(BaseCommand):
    help = "Create/update a second Treasure Hunt: A1 Health Museum (20 cases, 10 questions)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--force", action="store_true",
            help="Allow changing existing prompts even if student reports already exist.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        exhibition = Exhibition.objects.filter(slug="health-clinic").first()
        if exhibition and TreasureHuntReport.objects.filter(run__exhibition=exhibition).exists():
            existing_questions = {
                q.code: (q.prompt, q.hint)
                for q in ReportQuestion.objects.filter(exhibition=exhibition)
            }
            desired_questions = {code: (prompt, hint) for code, _, prompt, hint in QUESTIONS}
            if existing_questions != desired_questions and not options["force"]:
                raise CommandError(
                    "This Health Museum already has student reports and its question set differs. "
                    "Nothing was changed. Back up your database and use --force only if "
                    "you accept that old answers may no longer match updated prompts."
                )

        exhibition, _ = Exhibition.objects.update_or_create(
            slug="health-clinic",
            defaults={
                "title": "What's Wrong? · Health Discovery Museum",
                "subtitle": "Health problems · should · need to · have to",
                "introduction": (
                    "Look at the pictures. Read about each student. "
                    "Find the health problems. Open My Report and give advice. "
                    "Use should, need to, and have to."
                ),
                "is_active": True,
            },
        )

        for position, case in enumerate(CASES, start=1):
            Exhibit.objects.update_or_create(
                exhibition=exhibition,
                slug=case["slug"],
                defaults={
                    "title": case["title"],
                    "organization": f"Patient case {position:02d}",
                    "category": "Health problem",
                    "location": "Student story",
                    "salary": "",
                    "schedule": "",
                    "introduction": "Read. What is wrong?",
                    "requirements": case["symptoms"],
                    "responsibilities": case["context"],
                    "benefits": case["ideas"],
                    "extra_info": "Use the word bank. This is an English class activity, not real medical advice.",
                    "icon": "🩺",
                    "position": position,
                    "is_active": True,
                },
            )

        for code, position, prompt, hint in QUESTIONS:
            ReportQuestion.objects.update_or_create(
                exhibition=exhibition,
                code=code,
                defaults={"position": position, "prompt": prompt, "hint": hint, "required": True},
            )

        self.stdout.write(self.style.SUCCESS(
            "A1 Health Discovery Museum ready: "
            f"{exhibition.exhibits.count()} cases and {exhibition.questions.count()} questions. "
            "Career Gallery was not modified."
        ))
