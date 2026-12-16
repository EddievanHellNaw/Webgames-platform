from django.core.management.base import BaseCommand
from django.db import transaction

from word_heist import effects
from word_heist.models import (
    BoardSpecialSpace, BoardTemplate, ChallengeCategory, GameplayMode, HeistFeature,
    VocabularyActivity, VocabularyChallenge,
)

Format = VocabularyChallenge.Format

MARKET_RECOGNITION = [
    ("Which of these is a vegetable?", "Apple / Carrot / Chicken / Milk", "Carrot", "A carrot is a root vegetable."),
    ("Which of these is a dairy product?", "Rice / Cheese / Bread / Beef", "Cheese", "Cheese is made from milk."),
    ("Which of these is a beverage?", "Orange juice / Butter / Flour / Pasta", "Orange juice", "A beverage is a drink."),
    ("Where can you buy bread?", "Butcher's / Bakery / Pharmacy / Bookshop", "Bakery", "A bakery makes or sells bread."),
    ("Where can you buy fresh meat?", "Bakery / Butcher's / Library / Café", "Butcher's", "A butcher's shop sells meat."),
    ("Which of these is usually uncountable?", "Apple / Egg / Rice / Banana", "Rice", "We normally say some rice, not a rice."),
    ("Which of these is countable?", "Milk / Sugar / Egg / Flour", "Egg", "You can count one egg, two eggs, and so on."),
    ("Which of these is a container?", "Bottle / Cheese / Chicken / Rice", "Bottle", "A bottle is a container for liquids."),
    ("Which expression describes a unit of weight?", "Liter / Kilogram / Bottle / Cup", "Kilogram", "A kilogram measures mass, not volume."),
    ("Which of these is a fruit?", "Onion / Potato / Strawberry / Carrot", "Strawberry", "A strawberry is a fruit."),
    ("Which food is made from milk?", "Yogurt / Rice / Bread / Pasta", "Yogurt", "Yogurt is made by fermenting milk."),
    ("Which of these is a type of meat?", "Beef / Sugar / Lettuce / Butter", "Beef", "Beef is meat from cattle."),
]

MARKET_RECALL = [
    ("Complete: A _____ of bread.", "loaf", "A whole baked bread is a loaf."),
    ("Complete: A _____ of milk.", "carton / bottle", "Milk can be sold in cartons or bottles."),
    ("Complete: A _____ of grapes.", "bunch", "A bunch is a group of grapes growing together."),
    ("Complete: A _____ of tuna.", "can / tin", "Tuna can be sold in a can or tin."),
    ("Complete: A _____ of cake.", "slice / piece", "A cut portion of cake is a slice or piece."),
    ("Complete: A _____ of jam.", "jar", "Jam commonly comes in a jar."),
    ("Complete: A _____ of sugar.", "bag / packet / pack", "Sugar often comes in a bag, packet, or pack."),
    ("Complete: A _____ of water.", "bottle / glass / cup / jug", "Each accepted word names a container for water."),
    ("What shop sells bread and cakes?", "bakery / baker's / baker's shop", "A bakery sells baked goods."),
    ("What shop specializes in selling meat?", "butcher's / butcher / butcher shop / butcher's shop", "A butcher sells meat in a butcher's shop."),
    ("What is the yellow fruit commonly associated with monkeys?", "banana / bananas", "A ripe banana has a yellow peel."),
    ("What white drink comes from cows?", "milk / cow's milk / cows' milk", "Cows produce milk."),
]

PREFIXES = [
    ("Add a prefix to make happy negative.", "unhappy", "Un- means not: unhappy means not happy."),
    ("Add a prefix to make agree negative.", "disagree", "Dis- reverses the meaning: disagree means not agree."),
    ("Write the word that means to write again.", "rewrite", "Re- means again."),
    ("Add a prefix to make possible negative.", "impossible", "Im- is a form of in- meaning not, used here before p."),
    ("Add a prefix to make correct negative.", "incorrect", "In- means not: incorrect means not correct."),
    ("Add a prefix to make honest negative.", "dishonest", "Dis- adds a negative meaning."),
    ("Add a prefix to make appear mean to become invisible or cease to be seen.", "disappear", "Dis- reverses the meaning of appear."),
    ("Add a prefix to make heat mean to heat beforehand.", "preheat", "Pre- means before."),
    ("Add a prefix to make understand mean to understand incorrectly.", "misunderstand", "Mis- means wrongly or badly."),
    ("Add a prefix to make usual negative.", "unusual", "Un- means not."),
    ("Add a prefix to make legal negative.", "illegal", "Il- is a spelling of negative in- used before l."),
    ("Add a prefix to make regular negative.", "irregular", "Ir- is a spelling of negative in- used before r."),
]

SUFFIXES = [
    ("Change happy into a noun.", "happiness", "-ness forms a noun; the final y in happy changes to i."),
    ("Change teach into the noun for a person who teaches.", "teacher", "-er names the person who does the action."),
    ("Change careful into an adverb.", "carefully", "-ly turns careful into an adverb of manner."),
    ("Change hope into an adjective meaning without hope.", "hopeless", "-less means without."),
    ("Change care into an adjective meaning full of care or attention.", "careful", "-ful means full of or showing."),
    ("Change enjoy into an adjective meaning pleasant to experience.", "enjoyable", "-able means able to be: enjoyable means able to be enjoyed."),
    ("Change friend into a noun describing the relationship between friends.", "friendship", "-ship can name a relationship or state."),
    ("Change kind into a noun.", "kindness", "-ness forms a noun expressing a quality."),
    ("Change develop into a noun.", "development", "-ment forms a noun for the process or result."),
    ("Change quick into an adverb.", "quickly", "-ly turns quick into an adverb of manner."),
    ("Change help into an adjective meaning providing help.", "helpful", "-ful forms an adjective meaning providing or showing."),
    ("Change use into an adjective meaning having no use.", "useless", "-less means without."),
]

STUDENT_INSTRUCTIONS = (
    "Roll, then choose a square up to that many spaces away in one direction. "
    "Say your answer aloud. Answer correctly to move; land on a crown to capture it."
)


def seed_board():
    board, created = BoardTemplate.objects.get_or_create(name="The Royal Vault", defaults={
        "description": "Two rival crews infiltrate a royal vault and compete to capture its five valuable crowns.",
        "raven_start": [1, 0], "fox_start": [8, 9],
    })
    if created:
        for row, column in [(0, 5), (2, 7), (4, 4), (7, 3), (9, 2)]:
            board.treasures.create(row=row, column=column)
    seed_special_spaces(board)


FEATURES = (
    (effects.LOCKDOWN, "Security Lockdown", "⚠", 2, 2, "The guards have been alerted. Every step counts.", "Both crews can move at most two spaces per turn."),
    (effects.BLACKOUT, "Security Blackout", "ϟ", 1, 2, "The lights are out. Make your move before security returns.", "Both crews can move up to two spaces farther than their roll."),
    (effects.CIPHER, "Cracked Cipher", "⇄", 2, 1, "Someone has scrambled the code. Nothing works the way it used to.", "Horizontal and vertical moves swap their vocabulary categories."),
    (effects.FORTUNE, "Fortune's Favor", "⚄", 2, 1, "Luck is on your side tonight.", "Both crews roll two dice and keep the higher result."),
    (effects.TRANSFER, "Treasure Transfer", "♛", 0, 1, "Security has moved one of the treasures. Find its new location.", "One uncaptured crown moves to an empty square."),
    (effects.ESCAPE, "The Great Escape", "⇆", 0, 1, "A clever diversion has turned the entire heist upside down.", "The crews swap token positions without exchanging crowns or abilities."),
    (effects.INSIDE, "Inside Information", "✉", 0, 1, "A reliable informant revealed another way to crack the code.", "Choose either challenge category before locking a move."),
    (effects.KEY, "Skeleton Key", "⚿", 0, 1, "Every locked door has another way in.", "Retry a missed question with a different challenge from the same category."),
    (effects.SHUFFLE, "Crown Shuffle", "♛", 0, 1, "The vault has shifted.", "All unclaimed crowns move to new empty squares."),
)


def seed_special_spaces(board):
    features = {}
    for code, name, icon, duration, value, flavor, description in FEATURES:
        features[code], _ = HeistFeature.objects.get_or_create(code=code, defaults={
            "name": name, "icon": icon, "duration": duration, "value": value,
            "flavor": flavor, "description": description, "is_supply": code in effects.SUPPLIES,
        })
    coordinates = [(1, 2), (8, 7), (3, 3), (6, 6), (5, 1), (4, 8)]
    for index, ((row, column), event) in enumerate(zip(coordinates, FEATURES[:6], strict=True)):
        assignments = {
            GameplayMode.FIXED: features[event[0]], GameplayMode.MYSTERY: None,
            GameplayMode.SUPPLY: features[effects.KEY if index % 2 else effects.INSIDE],
        }
        for mode, feature in assignments.items():
            space = BoardSpecialSpace(board=board, mode=mode, row=row, column=column, feature=feature)
            if not board.special_spaces.filter(mode=mode, row=row, column=column).exists():
                space.clean()
                space.save()
    if not board.special_spaces.filter(mode=GameplayMode.FIXED, feature=features[effects.SHUFFLE]).exists():
        space = BoardSpecialSpace(board=board, mode=GameplayMode.FIXED, row=5, column=5,
                                  feature=features[effects.SHUFFLE])
        if (not board.special_spaces.filter(mode=space.mode, row=space.row, column=space.column).exists()
                and not board.treasures.filter(row=space.row, column=space.column).exists()
                and [space.row, space.column] not in [board.raven_start, board.fox_start]
                and space.row < board.height and space.column < board.width):
            space.save()


def seed_activity(title, level, description, focus, objectives, vertical, horizontal):
    vertical_category, _ = ChallengeCategory.objects.get_or_create(name=vertical)
    horizontal_category, _ = ChallengeCategory.objects.get_or_create(name=horizontal)
    activity, _ = VocabularyActivity.objects.get_or_create(title=title, level=level, defaults={
        "description": description, "vocabulary_focus": focus, "objectives": objectives,
        "vertical": vertical_category, "horizontal": horizontal_category,
        "teacher_instructions": "Brief both crews on the two challenge categories. Students discuss and say answers aloud; only the active player submits.",
        "student_instructions": STUDENT_INSTRUCTIONS,
    })
    return activity, vertical_category, horizontal_category


def seed_challenge(activity, category, prompt, kind, answers, explanation, *, options=""):
    activity.challenges.get_or_create(category=category, prompt=prompt, defaults={
        "format": kind, "accepted_answers": answers.split(" / "), "explanation": explanation,
        "options": options.split(" / ") if options else [],
    })


class Command(BaseCommand):
    help = "Seed the Royal Vault, the Market Heist, and the Affix Code."

    @transaction.atomic
    def handle(self, *args, **options):
        seed_board()
        market, recognition, recall = seed_activity(
            "The Market Heist", "English 1", "Navigate the vault using everyday market vocabulary (A1–A2).",
            "Food, drinks, containers, quantities and shops.",
            "Recognize and recall common food-related vocabulary.", "Vocabulary Recognition", "Vocabulary Recall",
        )
        for prompt, choices, answer, explanation in MARKET_RECOGNITION:
            seed_challenge(market, recognition, prompt, Format.CHOICE, answer, explanation, options=choices)
        for prompt, answers, explanation in MARKET_RECALL:
            kind = Format.COMPLETION if prompt.startswith("Complete:") else Format.SHORT
            seed_challenge(market, recall, prompt, kind, answers, explanation)

        affix, prefixes, suffixes = seed_activity(
            "The Affix Code", "English 4", "Crack vocabulary clues by transforming root words (A2–B1).",
            "Prefixes and suffixes.",
            "Recognize how affixes change the meaning or grammatical function of words.", "Prefixes", "Suffixes",
        )
        for category, bank in [(prefixes, PREFIXES), (suffixes, SUFFIXES)]:
            for prompt, answer, explanation in bank:
                seed_challenge(affix, category, prompt, Format.TRANSFORMATION, answer, explanation)
        self.stdout.write(self.style.SUCCESS("Word Heist starter content is ready."))
