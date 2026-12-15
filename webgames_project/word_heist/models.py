from django.core.exceptions import ValidationError
from django.db import models

from .rules import CREWS, coordinate, normalize


class ChallengeCategory(models.Model):
    name = models.CharField(max_length=100, unique=True)

    def __str__(self):
        return self.name


class VocabularyActivity(models.Model):
    level = models.CharField(max_length=20)
    title = models.CharField(max_length=120)
    description = models.TextField()
    vocabulary_focus = models.CharField(max_length=200)
    objectives = models.TextField()
    teacher_instructions = models.TextField()
    student_instructions = models.TextField()
    vertical = models.ForeignKey(ChallengeCategory, models.PROTECT, related_name="+")
    horizontal = models.ForeignKey(ChallengeCategory, models.PROTECT, related_name="+")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("level", "title")

    def __str__(self):
        return f"{self.title} ({self.level})"


class VocabularyChallenge(models.Model):
    class Format(models.TextChoices):
        CHOICE = "choice", "Multiple choice"
        BOOLEAN = "boolean", "True or false"
        SHORT = "short", "Short answer"
        COMPLETION = "completion", "Complete the phrase"
        TRANSFORMATION = "transformation", "Transform the word"
        IMAGE = "image", "Identify the image"

    activity = models.ForeignKey(VocabularyActivity, models.CASCADE, related_name="challenges")
    category = models.ForeignKey(ChallengeCategory, models.PROTECT)
    format = models.CharField(max_length=20, choices=Format.choices)
    prompt = models.TextField()
    instructions = models.TextField(blank=True)
    image = models.ImageField(upload_to="word_heist/challenges/", blank=True)
    image_alt = models.CharField(max_length=200, blank=True)
    options = models.JSONField(default=list, blank=True)
    accepted_answers = models.JSONField(default=list)
    explanation = models.TextField(blank=True)
    teacher_notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    @property
    def answer_options(self):
        return ["True", "False"] if self.format == self.Format.BOOLEAN else self.options

    def clean(self):
        super().clean()
        if self.image and not self.image_alt.strip():
            raise ValidationError({"image_alt": "Describe the image without revealing the answer."})
        if not isinstance(self.accepted_answers, list) or not self.accepted_answers or not all(
            isinstance(answer, str) and normalize(answer) for answer in self.accepted_answers
        ):
            raise ValidationError({"accepted_answers": "Enter a nonempty JSON list of accepted answers."})
        options = self.answer_options
        if not isinstance(options, list) or not all(isinstance(item, str) and normalize(item) for item in options):
            raise ValidationError({"options": "Enter a JSON list of nonempty options."})
        answers = {normalize(answer) for answer in self.accepted_answers}
        if options or self.format == self.Format.CHOICE:
            choices = {normalize(option) for option in options}
            if len(choices) < 2 or len(choices) != len(options) or len(answers) != 1 or not answers <= choices:
                raise ValidationError({"options": "Provide distinct options with exactly one correct option."})
        if self.format not in (self.Format.CHOICE, self.Format.BOOLEAN, self.Format.IMAGE) and options:
            raise ValidationError({"options": "This format uses typed answers."})

    def __str__(self):
        return self.prompt[:80]


class BoardTemplate(models.Model):
    name = models.CharField(max_length=120, unique=True)
    description = models.TextField()
    width = models.PositiveSmallIntegerField(default=10)
    height = models.PositiveSmallIntegerField(default=10)
    raven_start = models.JSONField(default=list, help_text="Zero-based [row, column]")
    fox_start = models.JSONField(default=list, help_text="Zero-based [row, column]")
    theme = models.CharField(max_length=40, default="vault")
    background = models.ImageField(upload_to="word_heist/boards/", blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class TreasurePlacement(models.Model):
    board = models.ForeignKey(BoardTemplate, models.CASCADE, related_name="treasures")
    row = models.PositiveSmallIntegerField()
    column = models.PositiveSmallIntegerField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=("board", "row", "column"), name="wh_unique_placement")]

    def __str__(self):
        return coordinate((self.row, self.column))


class GameplayMode(models.TextChoices):
    CLASSIC = "classic", "Classic"
    FIXED = "fixed", "Fixed Events"
    MYSTERY = "mystery", "Mystery Events"
    SUPPLY = "supply", "Supply Spaces"


class HeistFeature(models.Model):
    """Reusable event or supply definition; runs snapshot it by code."""

    code = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=100)
    description = models.TextField()
    flavor = models.TextField(blank=True)
    icon = models.CharField(max_length=12, blank=True)
    artwork = models.ImageField(upload_to="word_heist/features/", blank=True)
    duration = models.PositiveSmallIntegerField(default=0)
    value = models.PositiveSmallIntegerField(default=1)
    is_supply = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class BoardSpecialSpace(models.Model):
    board = models.ForeignKey(BoardTemplate, models.CASCADE, related_name="special_spaces")
    row = models.PositiveSmallIntegerField()
    column = models.PositiveSmallIntegerField()
    mode = models.CharField(max_length=10, choices=GameplayMode.choices)
    feature = models.ForeignKey(HeistFeature, models.PROTECT, null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("board", "mode", "row", "column"), name="wh_unique_special_space")]

    def clean(self):
        super().clean()
        if not self.board_id or self.row is None or self.column is None:
            return
        point = [self.row, self.column]
        board = self.board
        if (not 0 <= self.row < board.height or not 0 <= self.column < board.width
                or point in [board.raven_start, board.fox_start]
                or board.treasures.filter(row=self.row, column=self.column).exists()):
            raise ValidationError("A special space must be on an empty square, outside crew starts.")
        if self.mode == GameplayMode.CLASSIC:
            raise ValidationError("Classic has no special spaces.")
        if self.mode == GameplayMode.MYSTERY:
            if self.feature_id:
                raise ValidationError("Mystery spaces draw from the event pool.")
        elif not self.feature_id or self.feature.is_supply != (self.mode == GameplayMode.SUPPLY):
            raise ValidationError("Select a feature compatible with this mode.")


class WordHeistRun(models.Model):
    session = models.OneToOneField("game_sessions.GameSession", models.CASCADE, related_name="word_heist_run")
    configuration = models.JSONField()


class HeistMatch(models.Model):
    run = models.ForeignKey(WordHeistRun, models.CASCADE, related_name="matches")
    number = models.PositiveIntegerField()
    revision = models.PositiveIntegerField(default=0)
    winner = models.ForeignKey("HeistCrew", models.SET_NULL, null=True, related_name="+")
    started_at = models.DateTimeField(null=True)
    completed_at = models.DateTimeField(null=True)
    special_state = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ("number",)
        constraints = [models.UniqueConstraint(fields=("run", "number"), name="wh_unique_match")]


class HeistCrew(models.Model):
    match = models.ForeignKey(HeistMatch, models.CASCADE, related_name="crews")
    side = models.PositiveSmallIntegerField(choices=enumerate(CREWS))
    position = models.JSONField()
    next_player = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ("side",)
        constraints = [models.UniqueConstraint(fields=("match", "side"), name="wh_unique_crew")]

    def __str__(self):
        return self.get_side_display()


class HeistCrewMember(models.Model):
    crew = models.ForeignKey(HeistCrew, models.CASCADE, related_name="members")
    participant = models.OneToOneField("game_sessions.Participant", models.CASCADE, related_name="heist_member")

    class Meta:
        ordering = ("participant_id",)


class MatchTreasure(models.Model):
    match = models.ForeignKey(HeistMatch, models.CASCADE, related_name="treasures")
    row = models.PositiveSmallIntegerField()
    column = models.PositiveSmallIntegerField()
    origin = models.JSONField(null=True, blank=True)
    owner = models.ForeignKey(HeistCrew, models.SET_NULL, null=True, related_name="loot")

    class Meta:
        constraints = [models.UniqueConstraint(fields=("match", "row", "column"), name="wh_unique_treasure")]


class HeistTurn(models.Model):
    class Phase(models.TextChoices):
        ROLL = "roll", "Waiting for roll"
        DESTINATION = "destination", "Choosing a destination"
        ANSWER = "answer", "Waiting for answer"
        RETRY = "retry", "Deciding whether to retry"
        RESOLVING = "resolving", "Resolving"
        COMPLETED = "completed", "Completed"

    match = models.ForeignKey(HeistMatch, models.CASCADE, related_name="turns")
    number = models.PositiveIntegerField()
    crew = models.ForeignKey(HeistCrew, models.CASCADE, related_name="turns")
    member = models.ForeignKey(HeistCrewMember, models.CASCADE, related_name="turns")
    phase = models.CharField(max_length=16, choices=Phase.choices, default=Phase.ROLL)
    start = models.JSONField()
    dice = models.PositiveSmallIntegerField(null=True)
    dice_results = models.JSONField(default=list, blank=True)
    allowance = models.PositiveSmallIntegerField(null=True)
    axis = models.CharField(max_length=10, blank=True)
    attempts = models.JSONField(default=list, blank=True)
    direction = models.CharField(max_length=5, blank=True)
    distance = models.PositiveSmallIntegerField(null=True)
    destination = models.JSONField(null=True)
    challenge = models.JSONField(null=True)
    answer = models.TextField(blank=True)
    correct = models.BooleanField(null=True)
    teacher_override = models.BooleanField(default=False)
    disputed = models.BooleanField(default=False)
    final = models.JSONField(null=True)
    captured = models.ForeignKey(MatchTreasure, models.SET_NULL, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    rolled_at = models.DateTimeField(null=True)
    selected_at = models.DateTimeField(null=True)
    answered_at = models.DateTimeField(null=True)
    completed_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ("-number",)
        constraints = [models.UniqueConstraint(fields=("match", "number"), name="wh_unique_turn")]


class HeistEvent(models.Model):
    match = models.ForeignKey(HeistMatch, models.CASCADE, related_name="events")
    turn = models.ForeignKey(HeistTurn, models.SET_NULL, null=True, related_name="events")
    action = models.CharField(max_length=60)
    code = models.CharField(max_length=40, blank=True)
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-pk",)
