"""Teacher-owned activity editors shared by the three Creator Studio games."""

from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Q
from django.db.models.deletion import ProtectedError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.text import slugify
from django.views.decorators.http import require_http_methods, require_POST

from choose_adventure.models import AdventureStory, AutomaticRoute, StoryChoice
from roleplay.models import RoleCard, RolePlaySituation
from sessions.models import GameSession
from treasure_hunt.models import Exhibit, ExhibitSection, Exhibition, ReportQuestion

from .forms import (
    AdventureDetailsForm, ExhibitForm, ExhibitSectionForm, LegacyExhibitForm,
    ReportQuestionForm, RoleCardForm,
    RolePlayDetailsForm, TreasureHuntDetailsForm,
)


# Each game has a draft editor and game-specific child-content builder.
BUILDERS = {
    "role-play": {
        "label": "Role Play",
        "description": "Situations, student roles, and speaking missions",
        "model": RolePlaySituation,
        "form": RolePlayDetailsForm,
    },
    "treasure-hunt": {
        "label": "Treasure Hunt",
        "description": "Exhibitions, exhibits, and report questions",
        "model": Exhibition,
        "form": TreasureHuntDetailsForm,
    },
    "adventure": {
        "label": "Choose Your Own Adventure",
        "description": "Stories, characters, stations, and choices",
        "model": AdventureStory,
        "form": AdventureDetailsForm,
    },
}


def require_studio_teacher(request):
    if request.user.role not in {"TEACHER", "ADMIN"}:
        raise PermissionDenied("Creator Studio is for teachers.")


def unique_slug(model, title):
    max_length = model._meta.get_field("slug").max_length
    base = slugify(title)[:max_length].strip("-") or "activity"
    candidate = base
    suffix = 2
    while model.objects.filter(slug=candidate).exists():
        ending = f"-{suffix}"
        candidate = f"{base[:max_length - len(ending)].rstrip('-')}{ending}"
        suffix += 1
    return candidate


def unique_child_slug(model, exhibition, field_name, source):
    """Generate a stable, exhibition-local URL/answer key for a new child."""
    max_length = model._meta.get_field(field_name).max_length
    base = slugify(source)[:max_length].strip("-") or "item"
    candidate = base
    suffix = 2
    while model.objects.filter(exhibition=exhibition, **{field_name: candidate}).exists():
        ending = f"-{suffix}"
        candidate = f"{base[:max_length - len(ending)].rstrip('-')}{ending}"
        suffix += 1
    return candidate


def role_play_readiness(situation):
    """Return teacher-facing reasons a draft cannot enter game setup."""
    issues = []
    if not situation.student_briefing.strip():
        issues.append("Add a student briefing so players know the situation.")
    roles = list(situation.roles.filter(is_active=True))
    if sum(role.copies_available for role in roles) < 2:
        issues.append("Add at least two active role slots for a conversation.")
    if any(not role.objective.strip() for role in roles):
        issues.append("Give every active role an objective.")
    return issues


def has_session_using_content(runs):
    return runs.filter(
        Q(game_session__status=GameSession.Status.ACTIVE)
        | Q(game_session__status=GameSession.Status.LOBBY, game_session__participants__isnull=False)
    ).exists()


def has_live_role_play_run(situation):
    return has_session_using_content(situation.runs)


def editable_role_play(situation, *, allow_published=False):
    if situation.is_active and not allow_published:
        raise PermissionDenied("Unpublish this situation before editing its role cards.")
    if has_live_role_play_run(situation):
        raise PermissionDenied("End the existing session before changing its role cards.")


def treasure_hunt_readiness(exhibition):
    """Match the requirements of Treasure Hunt session creation."""
    issues = []
    if not exhibition.exhibits.filter(is_active=True).exists():
        issues.append("Add at least one active exhibit for students to explore.")
    if not exhibition.questions.exists():
        issues.append("Add at least one report question for students to answer.")
    return issues


def has_live_treasure_hunt_run(exhibition):
    return has_session_using_content(exhibition.runs)


def editable_treasure_hunt(exhibition, *, allow_published=False):
    if exhibition.is_active and not allow_published:
        raise PermissionDenied("Unpublish this exhibition before editing its content.")
    if has_live_treasure_hunt_run(exhibition):
        raise PermissionDenied("End the existing session before changing its content.")


def save_child_edit(form, child, activity, readiness):
    """Roll back edits that introduce a new publication blocker."""
    with transaction.atomic():
        existing = set(readiness(activity)) if activity.is_active else set()
        child.save()
        if activity.is_active:
            issues = [issue for issue in readiness(activity) if issue not in existing]
            if issues:
                transaction.set_rollback(True)
                for issue in issues:
                    form.add_error(None, issue)
                return False
    return True


@login_required
def creator_dashboard(request):
    require_studio_teacher(request)
    from .classroom_builders import CLASSROOM_BUILDERS

    collections = [
        {
            "kind": kind,
            "label": builder["label"],
            "description": builder["description"],
            "items": builder["model"].objects.filter(created_by=request.user).order_by("title"),
        }
        for kind, builder in BUILDERS.items()
    ]
    collections.extend({
        "kind": kind,
        "label": label,
        "description": description,
        "items": model.objects.filter(created_by=request.user),
        "classroom_builder": True,
    } for kind, (model, _, label, description) in CLASSROOM_BUILDERS.items())
    return render(
        request,
        "creator/dashboard.html",
        {"collections": collections},
    )


@login_required
def content_create(request, kind):
    require_studio_teacher(request)
    from .classroom_builders import CLASSROOM_BUILDERS, classroom_editor

    if kind in CLASSROOM_BUILDERS:
        return classroom_editor(request, kind)
    builder = BUILDERS.get(kind)
    if builder is None:
        raise Http404("Unknown activity type.")

    form = builder["form"](request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        activity = form.save(commit=False)
        activity.slug = unique_slug(builder["model"], activity.title)
        activity.created_by = request.user
        activity.is_active = False
        activity.save()
        messages.success(request, "Draft saved. You can now add the materials for your activity.")
        return redirect("creator:edit", kind=kind, pk=activity.pk)

    return render(request, "creator/details_form.html", {
        "form": form, "kind": kind, "label": builder["label"], "activity": None,
    })


@login_required
def content_edit(request, kind, pk):
    require_studio_teacher(request)
    from .classroom_builders import CLASSROOM_BUILDERS, classroom_editor

    if kind in CLASSROOM_BUILDERS:
        return classroom_editor(request, kind, pk)
    builder = BUILDERS.get(kind)
    if builder is None:
        raise Http404("Unknown activity type.")
    activity = get_object_or_404(builder["model"], pk=pk, created_by=request.user)
    if kind == "role-play" and request.method == "POST" and has_live_role_play_run(activity):
        raise PermissionDenied("End the existing session before changing its briefing.")
    if kind == "treasure-hunt" and request.method == "POST" and has_live_treasure_hunt_run(activity):
        raise PermissionDenied("End the existing session before changing its details.")
    if kind == "adventure" and request.method == "POST":
        from .adventure_builder import has_live_run
        if has_live_run(activity):
            raise PermissionDenied("End the existing session before changing its story.")
    form = builder["form"](request.POST or None, request.FILES or None, instance=activity)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Activity details saved.")
        return redirect("creator:edit", kind=kind, pk=activity.pk)

    context = {
        "form": form, "kind": kind, "label": builder["label"], "activity": activity,
    }
    if kind == "role-play":
        context.update({
            "role_cards": activity.roles.all(),
            "readiness_issues": role_play_readiness(activity),
            "has_live_run": has_live_role_play_run(activity),
            "role_slots": activity.total_role_slots,
        })
    elif kind == "treasure-hunt":
        context.update({
            "exhibits": activity.exhibits.all(),
            "questions": activity.questions.all(),
            "readiness_issues": treasure_hunt_readiness(activity),
            "has_live_run": has_live_treasure_hunt_run(activity),
        })
    elif kind == "adventure":
        from .adventure_builder import builder_context
        context.update(builder_context(activity))
    return render(request, "creator/details_form.html", context)


@login_required
@require_http_methods(["GET", "POST"])
def content_delete(request, kind, pk):
    """Delete unused owned content while keeping activities referenced by any run."""
    require_studio_teacher(request)
    builder = BUILDERS.get(kind)
    if builder is None:
        raise Http404("Unknown activity type.")
    activity = get_object_or_404(builder["model"], pk=pk, created_by=request.user)
    # Even an ended run still needs its source activity for reports and review.
    has_sessions = activity.runs.exists()
    if request.method == "POST":
        if has_sessions:
            messages.error(request, "This activity has been used in a session and cannot be deleted. Unpublish it to prevent future use.")
            return redirect("creator:edit", kind=kind, pk=pk)
        try:
            with transaction.atomic():
                if kind == "adventure":
                    # Choices and routes point to sibling stations with PROTECT.
                    # Remove these internal links before the story's cascade.
                    StoryChoice.objects.filter(station__story=activity).delete()
                    AutomaticRoute.objects.filter(station__story=activity).delete()
                activity.delete()
        except ProtectedError:
            # A concurrent or other protected reference must roll back the
            # whole operation, including Adventure's internal link deletions.
            messages.error(request, "This activity is referenced by other content and cannot be deleted.")
            return redirect("creator:edit", kind=kind, pk=pk)
        messages.success(request, f"{builder['label']} activity deleted.")
        return redirect("creator:dashboard")
    return render(request, "creator/confirm_delete.html", {
        "activity": activity, "kind": kind, "label": builder["label"],
        "has_sessions": has_sessions,
    })


@login_required
def role_card_create(request, pk):
    require_studio_teacher(request)
    situation = get_object_or_404(RolePlaySituation, pk=pk, created_by=request.user)
    editable_role_play(situation)
    form = RoleCardForm(request.POST or None, initial={"is_active": True})
    if request.method == "POST" and form.is_valid():
        role = form.save(commit=False)
        role.situation = situation
        role.save()
        messages.success(request, "Role card saved.")
        return redirect("creator:edit", kind="role-play", pk=pk)
    return render(request, "creator/role_card_form.html", {
        "form": form, "situation": situation, "role": None,
    })


@login_required
def role_card_edit(request, pk, role_pk):
    require_studio_teacher(request)
    situation = get_object_or_404(RolePlaySituation, pk=pk, created_by=request.user)
    role = get_object_or_404(RoleCard, pk=role_pk, situation=situation)
    editable_role_play(situation, allow_published=True)
    form = RoleCardForm(request.POST or None, instance=role)
    if request.method == "POST" and form.is_valid() and save_child_edit(form, role, situation, role_play_readiness):
        messages.success(request, "Role card updated.")
        return redirect("creator:edit", kind="role-play", pk=pk)
    return render(request, "creator/role_card_form.html", {
        "form": form, "situation": situation, "role": role,
    })


@login_required
@require_POST
def role_play_publish(request, pk):
    require_studio_teacher(request)
    situation = get_object_or_404(RolePlaySituation, pk=pk, created_by=request.user)
    if request.POST.get("action") == "unpublish":
        situation.is_active = False
        situation.save(update_fields=["is_active", "updated_at"])
        messages.success(request, "Situation unpublished. Existing sessions are unchanged.")
    elif request.POST.get("action") == "publish":
        issues = role_play_readiness(situation)
        if issues:
            for issue in issues:
                messages.error(request, issue)
        else:
            situation.is_active = True
            situation.save(update_fields=["is_active", "updated_at"])
            messages.success(request, "Situation published and available in game setup.")
    else:
        raise Http404("Unknown publishing action.")
    return redirect("creator:edit", kind="role-play", pk=pk)


def treasure_child_editor(request, pk, model, form_class, item_pk, item_label, key_field, source_field):
    """Create/edit one owned exhibit or question without exposing its stable key."""
    require_studio_teacher(request)
    exhibition = get_object_or_404(Exhibition, pk=pk, created_by=request.user)
    item = get_object_or_404(model, pk=item_pk, exhibition=exhibition) if item_pk else None
    editable_treasure_hunt(exhibition, allow_published=model is Exhibit and item is not None)
    legacy_exhibit = model is Exhibit and item is not None and any(
        getattr(item, field) for field in (
            "organization", "location", "salary", "schedule", "requirements",
            "responsibilities", "benefits", "extra_info",
        )
    )
    if legacy_exhibit:
        form_class = LegacyExhibitForm
    initial = {"is_active": True} if model is Exhibit else {"required": True}
    form = form_class(request.POST or None, instance=item, initial=initial)
    if request.method == "POST" and form.is_valid():
        saved_item = form.save(commit=False)
        if item is None:
            saved_item.exhibition = exhibition
            setattr(
                saved_item, key_field,
                unique_child_slug(model, exhibition, key_field, form.cleaned_data[source_field]),
            )
        if save_child_edit(form, saved_item, exhibition, treasure_hunt_readiness):
            messages.success(request, f"{item_label} saved.")
            if model is Exhibit and item is None:
                return redirect("creator:exhibit_edit", pk=pk, exhibit_pk=saved_item.pk)
            return redirect("creator:edit", kind="treasure-hunt", pk=pk)
    return render(request, "creator/treasure_child_form.html", {
        "form": form, "exhibition": exhibition, "item": item, "item_label": item_label,
        "sections": item.sections.all() if model is Exhibit and item else None,
        "legacy_exhibit": legacy_exhibit,
    })


@login_required
def exhibit_create(request, pk):
    return treasure_child_editor(request, pk, Exhibit, ExhibitForm, None, "Exhibit", "slug", "title")


@login_required
def exhibit_edit(request, pk, exhibit_pk):
    return treasure_child_editor(request, pk, Exhibit, ExhibitForm, exhibit_pk, "Exhibit", "slug", "title")


def owned_exhibit(request, pk, exhibit_pk):
    require_studio_teacher(request)
    exhibition = get_object_or_404(Exhibition, pk=pk, created_by=request.user)
    exhibit = get_object_or_404(Exhibit, pk=exhibit_pk, exhibition=exhibition)
    editable_treasure_hunt(exhibition, allow_published=True)
    return exhibition, exhibit


def exhibit_section_editor(request, pk, exhibit_pk, section_pk=None):
    exhibition, exhibit = owned_exhibit(request, pk, exhibit_pk)
    section = get_object_or_404(ExhibitSection, pk=section_pk, exhibit=exhibit) if section_pk else None
    form = ExhibitSectionForm(request.POST or None, instance=section)
    if request.method == "POST" and form.is_valid():
        saved_section = form.save(commit=False)
        saved_section.exhibit = exhibit
        saved_section.save()
        messages.success(request, "Exhibit section saved.")
        return redirect("creator:exhibit_edit", pk=pk, exhibit_pk=exhibit_pk)
    return render(request, "creator/treasure_child_form.html", {
        "form": form, "exhibition": exhibition, "exhibit": exhibit,
        "item": section, "item_label": "Exhibit section",
    })


@login_required
def exhibit_section_create(request, pk, exhibit_pk):
    return exhibit_section_editor(request, pk, exhibit_pk)


@login_required
def exhibit_section_edit(request, pk, exhibit_pk, section_pk):
    return exhibit_section_editor(request, pk, exhibit_pk, section_pk)


@login_required
@require_POST
def exhibit_section_remove(request, pk, exhibit_pk, section_pk):
    _, exhibit = owned_exhibit(request, pk, exhibit_pk)
    section = get_object_or_404(ExhibitSection, pk=section_pk, exhibit=exhibit)
    section.delete()
    messages.success(request, "Exhibit section removed.")
    return redirect("creator:exhibit_edit", pk=pk, exhibit_pk=exhibit_pk)


@login_required
def report_question_create(request, pk):
    return treasure_child_editor(
        request, pk, ReportQuestion, ReportQuestionForm, None,
        "Report question", "code", "prompt",
    )


@login_required
def report_question_edit(request, pk, question_pk):
    return treasure_child_editor(
        request, pk, ReportQuestion, ReportQuestionForm, question_pk,
        "Report question", "code", "prompt",
    )


@login_required
@require_POST
def treasure_hunt_publish(request, pk):
    require_studio_teacher(request)
    exhibition = get_object_or_404(Exhibition, pk=pk, created_by=request.user)
    if request.POST.get("action") == "unpublish":
        exhibition.is_active = False
        exhibition.save(update_fields=["is_active"])
        messages.success(request, "Exhibition unpublished. Existing sessions are unchanged.")
    elif request.POST.get("action") == "publish":
        issues = treasure_hunt_readiness(exhibition)
        if issues:
            for issue in issues:
                messages.error(request, issue)
        else:
            exhibition.is_active = True
            exhibition.save(update_fields=["is_active"])
            messages.success(request, "Exhibition published and available in game setup.")
    else:
        raise Http404("Unknown publishing action.")
    return redirect("creator:edit", kind="treasure-hunt", pk=pk)
