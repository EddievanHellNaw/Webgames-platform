"""Scoped forms for building a playable Choose Your Own Adventure story."""

import re

from django import forms

from choose_adventure.models import (
    AdventureCharacter, AutomaticRoute, AutomaticRouteWeight, StoryChoice,
    StoryChoiceWeight, StoryStation, StoryWeight,
)


class StoryWeightForm(forms.ModelForm):
    class Meta:
        model = StoryWeight
        fields = ("name", "description", "sort_order")


class AdventureCharacterForm(forms.ModelForm):
    class Meta:
        model = AdventureCharacter
        fields = (
            "name", "role", "description", "perspective", "portrait_image",
            "sort_order", "is_active",
        )


class StoryStationForm(forms.ModelForm):
    class Meta:
        model = StoryStation
        fields = (
            "title", "story_text", "station_type", "advance_mode",
            "scene_image", "is_start", "sort_order",
        )

    def clean(self):
        cleaned = super().clean()
        station_type = cleaned.get("station_type")
        mode = cleaned.get("advance_mode")
        if station_type == StoryStation.StationType.ENDING and mode != StoryStation.AdvanceMode.TERMINAL:
            self.add_error("advance_mode", "Ending stations must be terminal.")
        if mode == StoryStation.AdvanceMode.TERMINAL and station_type != StoryStation.StationType.ENDING:
            self.add_error("station_type", "Only ending stations can be terminal.")
        if cleaned.get("is_start") and station_type == StoryStation.StationType.ENDING:
            self.add_error("is_start", "An ending cannot be the start station.")
        return cleaned


class FlagListField(forms.CharField):
    """Friendly comma/newline input for the JSON flag lists already used by the engine."""

    def __init__(self, **kwargs):
        kwargs.setdefault("required", False)
        kwargs.setdefault("widget", forms.Textarea(attrs={"rows": 2}))
        super().__init__(**kwargs)

    def to_python(self, value):
        if isinstance(value, list):
            return value
        if not value:
            return []
        items = [item.strip() for item in re.split(r"[,\n]+", value) if item.strip()]
        if any(not re.fullmatch(r"[a-z][a-z0-9_-]*", item) for item in items):
            raise forms.ValidationError("Use lowercase flag names: letters, numbers, _ or -.")
        return list(dict.fromkeys(items))


class StoryChoiceForm(forms.ModelForm):
    set_flags = FlagListField(help_text="Optional flags gained by this choice, separated by commas.")
    required_flags = FlagListField(help_text="Optional flags the team must already have.")
    forbidden_flags = FlagListField(help_text="Optional flags that hide this choice.")

    class Meta:
        model = StoryChoice
        fields = (
            "text", "next_station", "containment_delta", "humanity_delta",
            "knowledge_delta", "sci_fi_delta", "cyberpunk_delta", "bio_horror_delta",
            "set_flags", "required_flags", "forbidden_flags",
            "required_dominant_genre", "min_containment", "min_humanity",
            "min_knowledge", "sort_order", "is_active",
        )

    def __init__(self, *args, story, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["next_station"].queryset = story.stations.all()
        for name in (
            "containment_delta", "humanity_delta", "knowledge_delta",
            "sci_fi_delta", "cyberpunk_delta", "bio_horror_delta",
        ):
            self.fields[name].required = False
            self.fields[name].initial = 0
        for name in ("set_flags", "required_flags", "forbidden_flags"):
            if self.instance.pk:
                self.fields[name].initial = ", ".join(getattr(self.instance, name) or [])

    def clean(self):
        cleaned = super().clean()
        for name in (
            "containment_delta", "humanity_delta", "knowledge_delta",
            "sci_fi_delta", "cyberpunk_delta", "bio_horror_delta",
        ):
            if cleaned.get(name) is None:
                cleaned[name] = 0
        return cleaned


class AutomaticRouteForm(forms.ModelForm):
    required_flags = FlagListField(help_text="Optional flags required to take this route.")
    forbidden_flags = FlagListField(help_text="Optional flags that block this route.")

    class Meta:
        model = AutomaticRoute
        fields = (
            "target_station", "label", "priority", "dominant_genre",
            "min_containment", "max_containment", "min_humanity", "max_humanity",
            "min_knowledge", "max_knowledge", "required_flags", "forbidden_flags",
        )

    def __init__(self, *args, story, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["target_station"].queryset = story.stations.all()
        for name in ("required_flags", "forbidden_flags"):
            if self.instance.pk:
                self.fields[name].initial = ", ".join(getattr(self.instance, name) or [])

    def clean(self):
        cleaned = super().clean()
        for name in ("containment", "humanity", "knowledge"):
            low, high = cleaned.get(f"min_{name}"), cleaned.get(f"max_{name}")
            if low is not None and high is not None and low > high:
                self.add_error(f"max_{name}", "Maximum must be at least the minimum.")
        return cleaned


class StoryChoiceWeightForm(forms.ModelForm):
    class Meta:
        model = StoryChoiceWeight
        fields = ("weight", "value")

    def __init__(self, *args, story, choice, **kwargs):
        super().__init__(*args, **kwargs)
        used = choice.weight_effects.exclude(pk=self.instance.pk).values_list("weight_id", flat=True)
        self.fields["weight"].queryset = story.weights.exclude(pk__in=used)


class AutomaticRouteWeightForm(forms.ModelForm):
    class Meta:
        model = AutomaticRouteWeight
        fields = ("weight", "minimum", "maximum")

    def __init__(self, *args, story, route, **kwargs):
        super().__init__(*args, **kwargs)
        used = route.weight_conditions.exclude(pk=self.instance.pk).values_list("weight_id", flat=True)
        self.fields["weight"].queryset = story.weights.exclude(pk__in=used)

    def clean(self):
        cleaned = super().clean()
        minimum, maximum = cleaned.get("minimum"), cleaned.get("maximum")
        if minimum is None and maximum is None:
            raise forms.ValidationError("Set a minimum, a maximum, or both.")
        if minimum is not None and maximum is not None and minimum > maximum:
            self.add_error("maximum", "Maximum must be at least the minimum.")
        return cleaned
