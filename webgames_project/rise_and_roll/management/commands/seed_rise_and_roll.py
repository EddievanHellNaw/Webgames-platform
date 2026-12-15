from django.core.management.base import BaseCommand
from django.db import transaction

from choose_adventure.models import AdventureStory
from rise_and_roll.models import Activity, Board, Challenge, Space


COMPLETIONS = [
    ("I enjoy _____ (cook) for my friends.", "cooking"),
    ("She avoids _____ (drive) at night.", "driving"),
    ("We finished _____ (clean) the kitchen.", "cleaning"),
    ("He suggested _____ (watch) a movie.", "watching"),
    ("They don't mind _____ (wait) for the bus.", "waiting"),
    ("I practice _____ (speak) English every day.", "speaking"),
    ("She keeps _____ (check) her phone.", "checking"),
    ("He misses _____ (play) soccer with his friends.", "playing"),
    ("I decided _____ (study) English.", "to study"),
    ("She hopes _____ (travel) next year.", "to travel"),
    ("We need _____ (buy) some food.", "to buy"),
    ("He promised _____ (help) his sister.", "to help"),
    ("They agreed _____ (meet) at six.", "to meet"),
    ("I want _____ (learn) a new language.", "to learn"),
    ("She offered _____ (carry) my bags.", "to carry"),
    ("We managed _____ (finish) the project.", "to finish"),
]
CORRECTIONS = [
    ("I enjoy to listen to music.", "I enjoy listening to music."),
    ("She decided going home.", "She decided to go home."),
    ("We avoid to eat fast food.", "We avoid eating fast food."),
    ("He wants buying a new phone.", "He wants to buy a new phone."),
    ("They finished to do their homework.", "They finished doing their homework."),
    ("I hope seeing you tomorrow.", "I hope to see you tomorrow."),
]
PERSONAL = [
    ("What do you enjoy doing on weekends?", "I enjoy reading on weekends.", "enjoy + gerund"),
    ("What do you hope to do next year?", "I hope to travel next year.", "hope + infinitive"),
    ("What activity do you avoid doing?", "I avoid driving at night.", "avoid + gerund"),
    ("What do you need to do after class?", "I need to catch the bus.", "need + infinitive"),
    ("What do you practice doing regularly?", "I practice speaking English.", "practice + gerund"),
    ("What do you want to learn in the future?", "I want to learn French.", "want + infinitive"),
    ("Suggest an activity for your team this weekend.", "I suggest going hiking.", "suggest + gerund"),
    ("Make a promise to one of your teammates.", "I promise to help you study.", "promise + infinitive"),
]


def rows():
    for prompt, example in COMPLETIONS:
        form = "to-infinitive" if example.startswith("to ") else "gerund"
        yield Challenge.Kind.COMPLETE, prompt, example, f"Check that the verb uses the {form}. A correct full sentence is fine."
    for prompt, example in CORRECTIONS:
        yield Challenge.Kind.TRANSFORM, f"Correct: {prompt}", example, "Check the verb pattern and that the original meaning is preserved."
    for index, (prompt, example, pattern) in enumerate(PERSONAL):
        kind = Challenge.Kind.QUESTION if index < 6 else Challenge.Kind.CREATE
        yield kind, prompt, example, f"Accept any grammatical response that uses {pattern}."


class Command(BaseCommand):
    help = "Create or refresh the English 4 Gerunds & Infinitives activity."

    @transaction.atomic
    def handle(self, *args, **options):
        slug = "gerunds-and-infinitives"
        activity = Activity.objects.filter(slug=slug).first()
        board = activity.board if activity else Board.objects.create(title="Gerunds Trail", size=30)
        board.title, board.size = "Gerunds Trail", 30
        board.save(update_fields=["title", "size"])
        activity, _ = Activity.objects.update_or_create(slug=slug, defaults={
            "board": board, "title": "Gerunds & Infinitives", "level": AdventureStory.EnglishLevel.ENGLISH_4,
            "focus": "Common verbs followed by gerunds or infinitives · CEFR A2–B1",
            "description": "Use common verbs followed by gerunds or infinitives in everyday situations.",
            "teacher_instructions": "Form teams and ask players to say their answers aloud before submitting. Review the target verb pattern, not an exact string.",
            "student_instructions": "Roll the dice, complete your challenge, and say your answer aloud. Write your answer and submit it for your teammates to review. If they approve your answer, you can keep your new position.",
        })
        kinds = Space.Kind
        for position, kind, effect in [
            (0, kinds.NORMAL, 0), (4, kinds.ADVANCE, 2), (7, kinds.TRAP, 3),
            (10, kinds.SHORTCUT, 16), (13, kinds.SKIP_TURN, 0), (17, kinds.SETBACK, -3),
            (20, kinds.ADVANCE, 2), (24, kinds.TRAP, 18), (27, kinds.SETBACK, -4),
            (30, kinds.FINISH, 0),
        ]:
            Space.objects.update_or_create(
                board=board, position=position, defaults={"kind": kind, "effect": effect}
            )
        for index, (kind, prompt, example, guidance) in enumerate(rows(), start=1):
            Challenge.objects.update_or_create(activity=activity, key=f"gerunds-{index:02}", defaults={
                "kind": kind, "prompt": prompt, "example": example, "reviewer_guidance": guidance,
            })
        self.stdout.write(self.style.SUCCESS("Gerunds & Infinitives is ready."))
