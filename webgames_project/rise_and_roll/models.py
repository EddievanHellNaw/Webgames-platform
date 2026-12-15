"""Reusable activity content and independent classroom team games."""
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from choose_adventure.models import AdventureStory


class Board(models.Model):
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="created_rise_boards",
    )
    title = models.CharField(max_length=120)
    size = models.PositiveSmallIntegerField(validators=[MinValueValidator(2), MaxValueValidator(200)])

    def __str__(self):
        return self.title


class Space(models.Model):
    class Kind(models.TextChoices):
        NORMAL = "NORMAL", "Trail"
        ADVANCE = "ADVANCE", "Advance"
        SETBACK = "SETBACK", "Setback"
        SHORTCUT = "SHORTCUT", "Shortcut"
        TRAP = "TRAP", "Trap"
        SKIP_TURN = "SKIP_TURN", "Skip turn"
        FINISH = "FINISH", "Finish"

    board = models.ForeignKey(Board, on_delete=models.CASCADE, related_name="spaces")
    position = models.PositiveSmallIntegerField()
    kind = models.CharField(max_length=12, choices=Kind.choices)
    effect = models.SmallIntegerField(default=0, help_text="Signed movement or absolute target.")

    class Meta:
        ordering = ["position"]
        constraints = [models.UniqueConstraint(fields=["board", "position"], name="rr_unique_space")]


class Activity(models.Model):
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="created_rise_activities",
    )
    is_shared = models.BooleanField(default=False)
    slug = models.SlugField(unique=True)
    title = models.CharField(max_length=120)
    description = models.TextField()
    level = models.PositiveSmallIntegerField(choices=AdventureStory.EnglishLevel.choices)
    focus = models.CharField(max_length=150)
    teacher_instructions = models.TextField()
    student_instructions = models.TextField()
    board = models.ForeignKey(Board, on_delete=models.PROTECT)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["level", "title"]

    def __str__(self):
        return self.title


class Challenge(models.Model):
    class Kind(models.TextChoices):
        QUESTION = "QUESTION", "Open-ended question"
        COMPLETE = "COMPLETE", "Sentence completion"
        TRANSFORM = "TRANSFORM", "Sentence transformation"
        CREATE = "CREATE", "Sentence creation"
        VOCABULARY = "VOCABULARY", "Vocabulary"

    activity = models.ForeignKey(Activity, on_delete=models.CASCADE, related_name="challenges")
    key = models.SlugField()
    kind = models.CharField(max_length=12, choices=Kind.choices)
    prompt = models.TextField()
    support = models.TextField(blank=True)
    example = models.TextField(blank=True)
    reviewer_guidance = models.TextField(blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["activity", "key"], name="rr_unique_challenge")]


class Run(models.Model):
    session = models.OneToOneField("game_sessions.GameSession", on_delete=models.CASCADE, related_name="rise_run")
    activity = models.ForeignKey(Activity, on_delete=models.PROTECT)
    # Snapshot content at creation so editing the bank cannot change an ongoing lesson.
    configuration = models.JSONField()


class Team(models.Model):
    spaces = models.JSONField(null=True, blank=True)

    @property
    def configuration(self):
        config = self.run.configuration
        return config if self.spaces is None else {**config, "spaces": self.spaces}

    run = models.ForeignKey(Run, on_delete=models.CASCADE, related_name="teams")
    number = models.PositiveSmallIntegerField()
    winner = models.ForeignKey("Player", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    revision = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["number"]
        constraints = [models.UniqueConstraint(fields=["run", "number"], name="rr_unique_team")]

    def __str__(self):
        return f"Team {self.number}"


class Player(models.Model):
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="players")
    participant = models.OneToOneField("game_sessions.Participant", on_delete=models.CASCADE)
    order = models.PositiveIntegerField()
    position = models.PositiveSmallIntegerField(default=0)
    skip_next = models.BooleanField(default=False)

    class Meta:
        ordering = ["order", "pk"]

    def __str__(self):
        return self.participant.display_name


class Turn(models.Model):
    class Phase(models.TextChoices):
        ROLL = "WAITING_FOR_ROLL", "Waiting for roll"
        ANSWER = "WAITING_FOR_ANSWER", "Waiting for answer"
        REVIEW = "WAITING_FOR_REVIEW", "Waiting for review"
        RESOLVING = "RESOLVING", "Resolving"
        COMPLETED = "COMPLETED", "Completed"

    class Outcome(models.TextChoices):
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        SKIPPED = "skipped", "Skipped"

    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="turns")
    player = models.ForeignKey(Player, on_delete=models.CASCADE, related_name="turns")
    number = models.PositiveIntegerField()
    phase = models.CharField(max_length=20, choices=Phase.choices, default=Phase.ROLL)
    start = models.PositiveSmallIntegerField()
    dice = models.PositiveSmallIntegerField(null=True)
    destination = models.PositiveSmallIntegerField(null=True)
    challenge = models.JSONField(null=True)
    outcome = models.CharField(max_length=10, choices=Outcome.choices, blank=True)
    final_position = models.PositiveSmallIntegerField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    rolled_at = models.DateTimeField(null=True)
    completed_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ["-number"]
        constraints = [
            models.UniqueConstraint(fields=["team", "number"], name="rr_unique_turn_number"),
            models.UniqueConstraint(
                fields=["team"], condition=~models.Q(phase="COMPLETED"), name="rr_one_open_turn"
            ),
        ]


class Answer(models.Model):
    turn = models.OneToOneField(Turn, on_delete=models.CASCADE, related_name="answer")
    text = models.TextField(max_length=2000)
    submitted_at = models.DateTimeField(auto_now_add=True)


class Vote(models.Model):
    turn = models.ForeignKey(Turn, on_delete=models.CASCADE, related_name="votes")
    reviewer = models.ForeignKey(Player, on_delete=models.CASCADE)
    approved = models.BooleanField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["turn", "reviewer"], name="rr_one_vote")]


class Event(models.Model):
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="events")
    turn = models.ForeignKey(Turn, on_delete=models.CASCADE, null=True)
    kind = models.CharField(max_length=24)
    message = models.CharField(max_length=300)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-pk"]
