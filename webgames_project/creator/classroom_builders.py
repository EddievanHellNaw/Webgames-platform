"""Creator Studio editors for Fantasy Roles and Rise & Roll."""

from collections import Counter

from django import forms
from django.contrib import messages
from django.core.validators import MinValueValidator
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from fantasy_roles.models import CharacterClass, Dungeon, DungeonRoom
from fantasy_roles.services import GRID_POSITIONS
from rise_and_roll.models import Activity, Board, Challenge, Space
from sessions.models import GameSession

from .views import unique_slug


class DungeonForm(forms.ModelForm):
    class Meta:
        model = Dungeon
        fields = ("name", "kingdom", "description", "image", "play_style")


class RoomForm(forms.ModelForm):
    difficulty = forms.IntegerField(min_value=1, max_value=5, initial=3)

    class Meta:
        model = DungeonRoom
        fields = ("name", "room_type", "difficulty", "flavor_text", "failure_text", "damage_on_failure")
        labels = {"name": "Room name", "flavor_text": "Room description"}
        widgets = {field: forms.Textarea(attrs={"rows": 2}) for field in ("flavor_text", "failure_text")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["name"].required = True
        self.fields["room_type"].choices = [
            (kind, label) for kind, label in DungeonRoom.RoomType.choices
            if kind != DungeonRoom.RoomType.BOSS
        ]


class DungeonRooms(forms.BaseInlineFormSet):
    def clean(self):
        super().clean()
        expected = set(self.get_queryset().values_list("pk", flat=True))
        submitted = [form.instance.pk for form in self.initial_forms]
        if len(submitted) != len(expected) or set(submitted) != expected:
            raise forms.ValidationError("The room list changed. Reload this builder before saving.")


RoomFormSet = forms.inlineformset_factory(
    Dungeon, DungeonRoom, form=RoomForm, formset=DungeonRooms, extra=1,
    max_num=len(GRID_POSITIONS), validate_max=True,
)


class CharacterForm(forms.ModelForm):
    class Meta:
        model = CharacterClass
        fields = ("name", "description", "image", "max_life", "action_points", "attack", "exclusive_dungeons")
        widgets = {"exclusive_dungeons": forms.CheckboxSelectMultiple}
        help_texts = {
            "exclusive_dungeons": "Select the dungeons where this character is allowed. Leave all unchecked to make it available in any of your sessions.",
        }

    def __init__(self, *args, teacher, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["exclusive_dungeons"].queryset = Dungeon.objects.filter(created_by=teacher)
        for name in ("max_life", "action_points", "attack"):
            field = self.fields[name]
            field.min_value = 1
            field.validators.append(MinValueValidator(1))
            field.widget.attrs["min"] = 1


SPECIAL_SPACES = {
    "advance": Space.Kind.ADVANCE,
    "setback": Space.Kind.SETBACK,
    "shortcut": Space.Kind.SHORTCUT,
    "trap": Space.Kind.TRAP,
    "skip_turn": Space.Kind.SKIP_TURN,
}


class RiseForm(forms.ModelForm):
    size = forms.IntegerField(
        label="Board spaces", min_value=2, max_value=200, initial=30,
        help_text="Includes the finish. The starting position is before space 1.",
    )
    prompts = forms.CharField(
        label="Challenge prompts", required=False, widget=forms.Textarea(attrs={"rows": 5}),
        help_text="Enter one prompt per line. At least one is needed to publish.",
    )
    advance = forms.IntegerField(label="Advance spaces", min_value=0, initial=0)
    advance_steps = forms.IntegerField(label="Move forward by", min_value=1, max_value=200, initial=2)
    setback = forms.IntegerField(label="Setback spaces", min_value=0, initial=0)
    setback_steps = forms.IntegerField(label="Move back by", min_value=1, max_value=200, initial=2)
    shortcut = forms.IntegerField(
        label="Shortcut spaces", min_value=0, initial=0, help_text="Jump to a random later space.",
    )
    trap = forms.IntegerField(
        label="Trap spaces", min_value=0, initial=0, help_text="Fall to a random earlier space.",
    )
    skip_turn = forms.IntegerField(label="Skip-turn spaces", min_value=0, initial=0)

    class Meta:
        model = Activity
        fields = ("title", "focus", "level", "description", "student_instructions", "teacher_instructions")
        labels = {"focus": "Topic"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("description", "student_instructions", "teacher_instructions"):
            self.fields[name].required = False
        if self.instance.pk:
            self.initial["size"] = self.instance.board.size
            effects = list(self.instance.board.spaces.values_list("kind", "effect"))
            counts = Counter(kind for kind, _ in effects)
            self.initial.update({field: counts[kind] for field, kind in SPECIAL_SPACES.items()})
            for field in ("advance", "setback"):
                for kind, effect in effects:
                    if kind == SPECIAL_SPACES[field]:
                        self.initial[f"{field}_steps"] = abs(effect)
                        break
            self.initial["prompts"] = "\n".join(self.instance.challenges.order_by("pk").values_list("prompt", flat=True))

    def clean(self):
        data = super().clean()
        if "size" in data and sum(data.get(field, 0) for field in SPECIAL_SPACES) >= data["size"]:
            self.add_error("size", "Leave the finish free: special spaces must total fewer than the board spaces.")
        return data

    def save_board(self, activity):
        board = activity.board if activity.board_id else Board(created_by=activity.created_by)
        board.title = activity.title
        board.size = self.cleaned_data["size"]
        board.save()
        activity.board = board
        board.spaces.all().delete()
        effects = {
            Space.Kind.ADVANCE: self.cleaned_data["advance_steps"],
            Space.Kind.SETBACK: -self.cleaned_data["setback_steps"],
        }
        spaces = [
            Space(board=board, kind=kind, effect=effects.get(kind, 0))
            for field, kind in SPECIAL_SPACES.items()
            for _ in range(self.cleaned_data[field])
        ]
        for position, space in enumerate(spaces, 1):
            space.position = position
        spaces.append(Space(board=board, kind=Space.Kind.FINISH, position=board.size))
        Space.objects.bulk_create(spaces)

    def save_prompts(self, activity):
        activity.challenges.all().delete()
        Challenge.objects.bulk_create([
            Challenge(activity=activity, key=f"prompt-{position}", kind=Challenge.Kind.QUESTION, prompt=line.strip())
            for position, line in enumerate(self.cleaned_data["prompts"].splitlines(), 1)
            if line.strip()
        ])


CLASSROOM_BUILDERS = {
    "fantasy-roles": (Dungeon, DungeonForm, "Fantasy Roles", "Dungeons and playable characters"),
    "fantasy-character": (CharacterClass, CharacterForm, "Fantasy Roles characters", ""),
    "rise-and-roll": (Activity, RiseForm, "Rise & Roll", "Board length, special spaces, and classroom challenges"),
}


def live_content(item):
    statuses = (GameSession.Status.LOBBY, GameSession.Status.ACTIVE)
    if isinstance(item, Dungeon):
        return (
            item.party_runs.filter(party__session__status__in=statuses).exists()
            or item.party_votes.filter(party__session__status__in=statuses).exists()
        )
    if isinstance(item, CharacterClass):
        return item.player_characters.filter(session__status__in=statuses).exists()
    # Rise & Roll snapshots the entire activity when a run is created.
    return False


def save_rooms(dungeon, rooms):
    for room in rooms.forms:
        if room.cleaned_data.get("DELETE") and room.instance.pk:
            room.instance.delete()
    saved_rooms = [room.save(commit=False) for room in rooms.forms if room.cleaned_data and not room.cleaned_data.get("DELETE")]
    next_number = max((room.number for room in saved_rooms if room.pk), default=0) + 1
    for index, room in enumerate(saved_rooms):
        room.dungeon = dungeon
        if not room.pk:
            room.number = next_number
            next_number += 1
        row, column = GRID_POSITIONS[index]
        room.grid_row, room.grid_col = row, column if row % 2 else 4 - column
        room.save()
    counts = Counter(room.room_type for room in saved_rooms)
    dungeon.room_count = len(saved_rooms)
    for kind in (DungeonRoom.RoomType.TRAP, DungeonRoom.RoomType.COMBAT, DungeonRoom.RoomType.TREASURE, DungeonRoom.RoomType.SPECIAL):
        setattr(dungeon, f"{kind.lower()}_room_count", counts[kind])
    dungeon.recalculate_difficulty_rating(save=False)
    dungeon.save(update_fields=["room_count", "trap_room_count", "combat_room_count", "treasure_room_count",
                                "special_room_count", "difficulty_rating"])


@require_http_methods(["GET", "POST"])
@transaction.atomic
def classroom_editor(request, kind, pk=None):
    model, form_class, label, _ = CLASSROOM_BUILDERS[kind]
    is_post = request.method == "POST"
    queryset = model.objects.select_for_update() if is_post else model.objects.all()
    item = get_object_or_404(queryset, pk=pk, created_by=request.user) if pk else model()
    existing = bool(item.pk)
    locked = existing and live_content(item)
    action = request.POST.get("action", "draft")
    if is_post and action not in {"draft", "publish", "unpublish"}:
        raise Http404("Unknown builder action.")
    if is_post and locked:
        messages.error(request, "Finish the session before changing this content.")
        return redirect("creator:edit", kind=kind, pk=pk)
    if is_post and action == "unpublish":
        if not existing:
            raise Http404("No published content to unpublish.")
        item.is_active = False
        item.save(update_fields=["is_active"])
        messages.success(request, "Unpublished.")
        return redirect("creator:edit", kind=kind, pk=pk)

    kwargs = {"teacher": request.user} if model is CharacterClass else {}
    form = form_class(
        request.POST if is_post else None, request.FILES if is_post else None, instance=item, **kwargs,
    )
    rooms = RoomFormSet(request.POST if is_post else None, instance=item, prefix="rooms") if model is Dungeon else None
    if is_post:
        valid = form.is_valid()
        if rooms is not None:
            valid = rooms.is_valid() and valid
        publishing = action == "publish" or (existing and item.is_active)
        if valid and publishing:
            if rooms is not None and not any(room.cleaned_data and not room.cleaned_data.get("DELETE") for room in rooms):
                form.add_error(None, "Add at least one room before publishing.")
            if model is Activity and not form.cleaned_data["prompts"].strip():
                form.add_error("prompts", "Add at least one challenge before publishing.")
        if valid and not form.errors:
            item = form.save(commit=False)
            if not existing:
                item.created_by = request.user
                item.slug = unique_slug(model, item.title if model is Activity else item.name)
            item.is_active = publishing
            if model is Activity:
                form.save_board(item)
            item.save()
            form.save_m2m()
            if rooms is not None:
                save_rooms(item, rooms)
            if model is Activity:
                form.save_prompts(item)
            messages.success(request, "Published." if publishing else "Draft saved.")
            return redirect("creator:edit", kind=kind, pk=item.pk)

    sections = [("Details", list(form))]
    if model is Activity:
        board_fields = ("size", "advance", "advance_steps", "setback", "setback_steps", "shortcut", "trap", "skip_turn")
        sections = [
            ("Lesson", [field for field in form if field.name not in board_fields]),
            ("Board and special spaces", [form[field] for field in board_fields]),
        ]
    return render(request, "creator/classroom_builder.html", {
        "kind": kind, "label": label, "item": item if existing else None,
        "form": form, "sections": sections, "rooms": rooms, "locked": locked,
    })
