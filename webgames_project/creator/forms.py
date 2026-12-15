from django import forms

from choose_adventure.models import AdventureStory
from roleplay.models import RoleCard, RolePlaySituation
from treasure_hunt.models import Exhibit, ExhibitSection, Exhibition, ReportQuestion


class RolePlayDetailsForm(forms.ModelForm):
    class Meta:
        model = RolePlaySituation
        fields = (
            "title", "summary", "student_briefing", "teacher_notes",
            "language_target",
        )

    def clean_student_briefing(self):
        briefing = self.cleaned_data["student_briefing"]
        if self.instance.pk and self.instance.is_active and not briefing:
            raise forms.ValidationError(
                "Unpublish this situation before clearing its student briefing."
            )
        return briefing


class RoleCardForm(forms.ModelForm):
    class Meta:
        model = RoleCard
        fields = (
            "name", "character_name", "public_description", "private_briefing",
            "objective", "secret_information", "useful_language",
            "copies_available", "sort_order", "is_active",
        )

    def clean_copies_available(self):
        copies = self.cleaned_data["copies_available"]
        if copies < 1:
            raise forms.ValidationError("Give this role at least one available copy.")
        return copies


class TreasureHuntDetailsForm(forms.ModelForm):
    class Meta:
        model = Exhibition
        fields = (
            "title", "subtitle", "introduction", "gallery_heading",
            "report_instructions",
        )


class ExhibitForm(forms.ModelForm):
    class Meta:
        model = Exhibit
        fields = (
            "title", "category", "caption", "introduction", "icon",
            "position", "is_active",
        )


class LegacyExhibitForm(ExhibitForm):
    """Keep earlier job-style Creator exhibits editable without imposing those fields on new work."""

    class Meta(ExhibitForm.Meta):
        fields = ExhibitForm.Meta.fields + (
            "organization", "location", "salary", "schedule", "requirements",
            "responsibilities", "benefits", "extra_info",
        )


class ExhibitSectionForm(forms.ModelForm):
    class Meta:
        model = ExhibitSection
        fields = ("heading", "body", "display_style", "position")


class ReportQuestionForm(forms.ModelForm):
    class Meta:
        model = ReportQuestion
        fields = ("prompt", "hint", "position", "required")


class AdventureDetailsForm(forms.ModelForm):
    class Meta:
        model = AdventureStory
        fields = (
            "title", "cover_image", "english_level", "grammar_focus", "description",
            "introduction",
        )
