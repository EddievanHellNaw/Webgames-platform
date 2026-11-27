from django.conf import settings
from django.db import models
from sessions.models import GameSession, Participant


class Exhibition(models.Model):
    """A reusable gallery that can be played in multiple class sessions."""

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name="created_exhibitions",
    )
    slug = models.SlugField(max_length=100, unique=True)
    title = models.CharField(max_length=150)
    subtitle = models.CharField(max_length=220, blank=True)
    introduction = models.TextField(blank=True)
    gallery_heading = models.CharField(
        max_length=160, blank=True,
        help_text="Optional heading above the exhibits, such as 'Meet the patients'.",
    )
    report_instructions = models.TextField(
        blank=True,
        help_text="Optional instructions above the student report questions.",
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["title"]

    def __str__(self):
        return self.title


class Exhibit(models.Model):
    """One discovery point in an exhibition (not necessarily a job)."""

    exhibition = models.ForeignKey(Exhibition, on_delete=models.CASCADE, related_name="exhibits")
    slug = models.SlugField(max_length=100)
    title = models.CharField(max_length=140)
    organization = models.CharField(max_length=160, blank=True)
    category = models.CharField(
        max_length=100, blank=True,
        help_text="Any grouping you choose, such as People, Places, or Clues.",
    )
    caption = models.CharField(
        max_length=160, blank=True,
        help_text="Optional short line on the exhibit card.",
    )
    location = models.CharField(max_length=200, blank=True)
    salary = models.CharField(max_length=150, blank=True)
    schedule = models.CharField(max_length=150, blank=True)
    introduction = models.TextField(blank=True)
    requirements = models.TextField(blank=True, help_text="One requirement per line")
    responsibilities = models.TextField(blank=True, help_text="One responsibility per line")
    benefits = models.TextField(blank=True, help_text="One benefit per line")
    extra_info = models.TextField(blank=True)
    icon = models.CharField(max_length=8, default="📋")
    position = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["position", "pk"]
        constraints = [
            models.UniqueConstraint(fields=["exhibition", "slug"], name="unique_treasure_exhibit_slug")
        ]

    def __str__(self):
        return f"{self.exhibition}: {self.title}"


class ExhibitSection(models.Model):
    """Teacher-named, ordered content block within an exhibit."""

    class DisplayStyle(models.TextChoices):
        PARAGRAPH = "PARAGRAPH", "Paragraph"
        BULLETS = "BULLETS", "Bullet list"

    exhibit = models.ForeignKey(Exhibit, on_delete=models.CASCADE, related_name="sections")
    heading = models.CharField(max_length=160)
    body = models.TextField(help_text="For a bullet list, put one item on each line.")
    display_style = models.CharField(
        max_length=20, choices=DisplayStyle.choices, default=DisplayStyle.PARAGRAPH,
    )
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["position", "pk"]

    def __str__(self):
        return f"{self.exhibit.title}: {self.heading}"


class ReportQuestion(models.Model):
    exhibition = models.ForeignKey(Exhibition, on_delete=models.CASCADE, related_name="questions")
    code = models.SlugField(max_length=80)
    prompt = models.TextField()
    hint = models.CharField(max_length=250, blank=True)
    position = models.PositiveIntegerField(default=0)
    required = models.BooleanField(default=True)

    class Meta:
        ordering = ["position", "pk"]
        constraints = [
            models.UniqueConstraint(fields=["exhibition", "code"], name="unique_treasure_question_code")
        ]

    def __str__(self):
        return self.prompt[:85]


class TreasureHuntRun(models.Model):
    game_session = models.OneToOneField(
        GameSession, on_delete=models.CASCADE, related_name="treasure_hunt_run"
    )
    exhibition = models.ForeignKey(Exhibition, on_delete=models.PROTECT, related_name="runs")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.exhibition.title} ({self.game_session.join_code})"


class TreasureHuntReport(models.Model):
    run = models.ForeignKey(TreasureHuntRun, on_delete=models.CASCADE, related_name="reports")
    participant = models.ForeignKey(Participant, on_delete=models.CASCADE, related_name="treasure_reports")
    answers = models.JSONField(default=dict, blank=True)
    updated_at = models.DateTimeField(auto_now=True)
    submitted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["run", "participant"], name="unique_treasure_run_report")
        ]

    @property
    def completed(self):
        return self.submitted_at is not None

    def __str__(self):
        return f"{self.participant.display_name} — {self.run}"
