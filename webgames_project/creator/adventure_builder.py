"""Teacher-owned adventure authoring, including custom score effects and routes."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.text import slugify
from django.views.decorators.http import require_POST

from choose_adventure.models import (
    AdventureCharacter, AdventureStory, AdventureTeam, AutomaticRoute, AutomaticRouteWeight,
    StoryChoice, StoryChoiceWeight, StoryStation, StoryWeight,
)
from choose_adventure.services import (
    MAX_AUTOMATIC_STEPS, first_matching_automatic_route, get_available_choices,
)
from sessions.models import GameSession

from .adventure_forms import (
    AdventureCharacterForm, AutomaticRouteForm, AutomaticRouteWeightForm,
    StoryChoiceForm, StoryChoiceWeightForm, StoryStationForm, StoryWeightForm,
)
from .adventure_graph import BUILTIN_SCORES, story_graph


def owned_story(request, pk):
    if request.user.role not in {"TEACHER", "ADMIN"}:
        raise PermissionDenied("Creator Studio is for teachers.")
    return get_object_or_404(AdventureStory, pk=pk, created_by=request.user)


def has_live_run(story):
    return story.runs.filter(
        session__status__in=(GameSession.Status.LOBBY, GameSession.Status.ACTIVE)
    ).exists()


def editable_story(story):
    if story.is_active:
        raise PermissionDenied("Unpublish this story before editing its cards.")
    if has_live_run(story):
        raise PermissionDenied("End the existing session before changing its story.")


def unique_story_key(model, story, field, source):
    max_length = model._meta.get_field(field).max_length
    base = slugify(source)[:max_length].strip("-") or "item"
    candidate = base
    suffix = 2
    while model.objects.filter(story=story, **{field: candidate}).exists():
        ending = f"-{suffix}"
        candidate = f"{base[:max_length - len(ending)].rstrip('-')}{ending}"
        suffix += 1
    return candidate


def route_is_fallback(route):
    return not any((
        route.dominant_genre, route.min_containment is not None,
        route.max_containment is not None, route.min_humanity is not None,
        route.max_humanity is not None, route.min_knowledge is not None,
        route.max_knowledge is not None, route.required_flags,
        route.forbidden_flags, route.weight_conditions.exists(),
    ))


def opening_issue(start):
    """Check the opening with a fresh team's default scores and flags, without saving."""
    team = AdventureTeam(current_station=start)
    visited = set()
    while team.current_station.advance_mode == StoryStation.AdvanceMode.AUTO:
        station = team.current_station
        if station.pk in visited:
            return f'The opening automatic routes loop at "{station.title}".'
        if len(visited) == MAX_AUTOMATIC_STEPS:
            return f'The opening exceeds {MAX_AUTOMATIC_STEPS} automatic routes.'
        visited.add(station.pk)
        route = first_matching_automatic_route(team)
        if route is None or route.target_station.story_id != start.story_id:
            return f'No automatic route from "{station.title}" can advance a new team in this story.'
        team.current_station = route.target_station

    station = team.current_station
    if station.advance_mode == StoryStation.AdvanceMode.CHOICE and not get_available_choices(team):
        return f'New teams have no available choice at "{station.title}".'
    return None


def story_readiness(story):
    """Check the graph and runtime prerequisites before exposing a story to classes."""
    issues = []
    stations = list(story.stations.all())
    starts = [station for station in stations if station.is_start]
    if not story.characters.filter(is_active=True).exists():
        issues.append("Add at least one active character for teams to choose.")
    if len(starts) != 1:
        issues.append("Choose exactly one start station.")
    if not any(station.station_type == StoryStation.StationType.ENDING for station in stations):
        issues.append("Add at least one ending station.")

    for station in stations:
        if station.station_type == StoryStation.StationType.ENDING:
            if station.advance_mode != StoryStation.AdvanceMode.TERMINAL:
                issues.append(f'Ending "{station.title}" must be terminal.')
        elif station.advance_mode == StoryStation.AdvanceMode.CHOICE:
            choices = list(station.choices.filter(is_active=True).select_related("next_station"))
            if not choices:
                issues.append(f'Add an active choice card to "{station.title}".')
            if any(choice.next_station.story_id != story.pk for choice in choices):
                issues.append(f'Choice cards at "{station.title}" must lead within this story.')
        elif station.advance_mode == StoryStation.AdvanceMode.AUTO:
            routes = list(station.automatic_routes.select_related("target_station"))
            fallback_routes = [route for route in routes if route_is_fallback(route)]
            if not fallback_routes:
                issues.append(f'Add an unconditional fallback route to "{station.title}".')
            elif any(
                route.priority <= max(fallback.priority for fallback in fallback_routes)
                for route in routes if route not in fallback_routes
            ):
                issues.append(
                    f'Conditional routes at "{station.title}" must have a higher priority than its fallback.'
                )
            if any(route.target_station.story_id != story.pk for route in routes):
                issues.append(f'Routes at "{station.title}" must lead within this story.')
        else:
            issues.append(f'"{station.title}" must use choices, automatic routing, or be an ending.')

    # This is reachability, not proof that every branch terminates: cycles may
    # be intentional. The visited set keeps those cycles from trapping the check.
    if len(starts) == 1 and stations:
        visited = set()
        pending = [starts[0]]
        found_ending = False
        while pending:
            station = pending.pop()
            if station.pk in visited:
                continue
            visited.add(station.pk)
            if station.station_type == StoryStation.StationType.ENDING:
                found_ending = True
                break
            if station.advance_mode == StoryStation.AdvanceMode.CHOICE:
                pending.extend(
                    choice.next_station for choice in station.choices.filter(is_active=True).select_related("next_station")
                    if choice.next_station.story_id == story.pk
                )
            elif station.advance_mode == StoryStation.AdvanceMode.AUTO:
                pending.extend(
                    route.target_station for route in station.automatic_routes.select_related("target_station")
                    if route.target_station.story_id == story.pk
                )
        if not found_ending:
            issues.append("Connect the start station to at least one ending.")
        elif not issues:
            issue = opening_issue(starts[0])
            if issue:
                issues.append(issue)
    return issues


def builder_context(story):
    return {
        "story_graph": story_graph(story),
        "graph_builtin_scores": BUILTIN_SCORES,
        "adventure_weights": story.weights.all(),
        "adventure_characters": story.characters.all(),
        "adventure_stations": story.stations.all(),
        "readiness_issues": story_readiness(story),
        "has_live_run": has_live_run(story),
    }


def item_page(request, story, form, label, back_url, item=None, **extra):
    return render(request, "creator/adventure_item_form.html", {
        "story": story, "form": form, "item": item, "item_label": label,
        "back_url": back_url, **extra,
    })


@login_required
def weight_editor(request, pk, weight_pk=None):
    story = owned_story(request, pk)
    editable_story(story)
    weight = get_object_or_404(StoryWeight, pk=weight_pk, story=story) if weight_pk else None
    form = StoryWeightForm(request.POST or None, instance=weight)
    if request.method == "POST" and form.is_valid():
        saved = form.save(commit=False)
        saved.story = story
        if weight is None:
            saved.slug = unique_story_key(StoryWeight, story, "slug", saved.name)
        saved.save()
        return redirect("creator:edit", kind="adventure", pk=pk)
    return item_page(request, story, form, "Weight", reverse("creator:edit", args=["adventure", pk]), weight)


@login_required
@require_POST
def weight_remove(request, pk, weight_pk):
    story = owned_story(request, pk)
    editable_story(story)
    weight = get_object_or_404(StoryWeight, pk=weight_pk, story=story)
    if weight.choice_effects.exists() or weight.route_conditions.exists():
        messages.error(request, "Remove this weight from choice cards and routes first.")
    else:
        weight.delete()
        messages.success(request, "Weight removed.")
    return redirect("creator:edit", kind="adventure", pk=pk)


@login_required
def character_editor(request, pk, character_pk=None):
    story = owned_story(request, pk)
    editable_story(story)
    character = get_object_or_404(AdventureCharacter, pk=character_pk, story=story) if character_pk else None
    form = AdventureCharacterForm(
        request.POST or None, request.FILES or None, instance=character,
        initial={"is_active": True} if character is None else None,
    )
    if request.method == "POST" and form.is_valid():
        saved = form.save(commit=False)
        saved.story = story
        saved.save()
        return redirect("creator:edit", kind="adventure", pk=pk)
    return item_page(request, story, form, "Character", reverse("creator:edit", args=["adventure", pk]), character)


@login_required
def station_editor(request, pk, station_pk=None):
    story = owned_story(request, pk)
    editable_story(story)
    station = get_object_or_404(StoryStation, pk=station_pk, story=story) if station_pk else None
    form = StoryStationForm(request.POST or None, request.FILES or None, instance=station)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            saved = form.save(commit=False)
            saved.story = story
            if station is None:
                saved.slug = unique_story_key(StoryStation, story, "slug", saved.title)
            if saved.is_start:
                story.stations.exclude(pk=saved.pk).filter(is_start=True).update(is_start=False)
            saved.save()
        return redirect("creator:station_edit", pk=pk, station_pk=saved.pk)
    return item_page(
        request, story, form, "Station", reverse("creator:edit", args=["adventure", pk]), station,
        station=station,
    )


@login_required
def choice_editor(request, pk, station_pk, choice_pk=None):
    story = owned_story(request, pk)
    editable_story(story)
    station = get_object_or_404(StoryStation, pk=station_pk, story=story)
    if station.advance_mode != StoryStation.AdvanceMode.CHOICE:
        raise PermissionDenied("This station does not use choice cards.")
    choice = get_object_or_404(StoryChoice, pk=choice_pk, station=station) if choice_pk else None
    form = StoryChoiceForm(
        request.POST or None, instance=choice, story=story,
        initial={"is_active": True} if choice is None else None,
    )
    if request.method == "POST" and form.is_valid():
        saved = form.save(commit=False)
        saved.station = station
        saved.save()
        return redirect("creator:choice_edit", pk=pk, station_pk=station_pk, choice_pk=saved.pk)
    return item_page(
        request, story, form, "Choice card", reverse("creator:station_edit", args=[pk, station_pk]), choice,
        choice=choice, station=station,
    )


@login_required
def route_editor(request, pk, station_pk, route_pk=None):
    story = owned_story(request, pk)
    editable_story(story)
    station = get_object_or_404(StoryStation, pk=station_pk, story=story)
    if station.advance_mode != StoryStation.AdvanceMode.AUTO:
        raise PermissionDenied("This station does not use automatic routes.")
    route = get_object_or_404(AutomaticRoute, pk=route_pk, station=station) if route_pk else None
    form = AutomaticRouteForm(request.POST or None, instance=route, story=story)
    if request.method == "POST" and form.is_valid():
        saved = form.save(commit=False)
        saved.station = station
        saved.save()
        return redirect("creator:route_edit", pk=pk, station_pk=station_pk, route_pk=saved.pk)
    return item_page(
        request, story, form, "Automatic route", reverse("creator:station_edit", args=[pk, station_pk]), route,
        route=route, station=station,
    )


@login_required
@require_POST
def route_remove(request, pk, station_pk, route_pk):
    story = owned_story(request, pk)
    editable_story(story)
    station = get_object_or_404(StoryStation, pk=station_pk, story=story)
    get_object_or_404(AutomaticRoute, pk=route_pk, station=station).delete()
    return redirect("creator:station_edit", pk=pk, station_pk=station_pk)


@login_required
def choice_weight_editor(request, pk, station_pk, choice_pk, effect_pk=None):
    story = owned_story(request, pk)
    editable_story(story)
    station = get_object_or_404(StoryStation, pk=station_pk, story=story)
    choice = get_object_or_404(StoryChoice, pk=choice_pk, station=station)
    effect = get_object_or_404(StoryChoiceWeight, pk=effect_pk, choice=choice) if effect_pk else None
    form = StoryChoiceWeightForm(request.POST or None, instance=effect, story=story, choice=choice)
    if request.method == "POST" and form.is_valid():
        saved = form.save(commit=False)
        saved.choice = choice
        saved.save()
        return redirect("creator:choice_edit", pk=pk, station_pk=station_pk, choice_pk=choice_pk)
    return item_page(
        request, story, form, "Choice weight value",
        reverse("creator:choice_edit", args=[pk, station_pk, choice_pk]), effect,
    )


@login_required
@require_POST
def choice_weight_remove(request, pk, station_pk, choice_pk, effect_pk):
    story = owned_story(request, pk)
    editable_story(story)
    station = get_object_or_404(StoryStation, pk=station_pk, story=story)
    choice = get_object_or_404(StoryChoice, pk=choice_pk, station=station)
    get_object_or_404(StoryChoiceWeight, pk=effect_pk, choice=choice).delete()
    return redirect("creator:choice_edit", pk=pk, station_pk=station_pk, choice_pk=choice_pk)


@login_required
def route_weight_editor(request, pk, station_pk, route_pk, condition_pk=None):
    story = owned_story(request, pk)
    editable_story(story)
    station = get_object_or_404(StoryStation, pk=station_pk, story=story)
    route = get_object_or_404(AutomaticRoute, pk=route_pk, station=station)
    condition = get_object_or_404(AutomaticRouteWeight, pk=condition_pk, route=route) if condition_pk else None
    form = AutomaticRouteWeightForm(request.POST or None, instance=condition, story=story, route=route)
    if request.method == "POST" and form.is_valid():
        saved = form.save(commit=False)
        saved.route = route
        saved.save()
        return redirect("creator:route_edit", pk=pk, station_pk=station_pk, route_pk=route_pk)
    return item_page(
        request, story, form, "Route weight condition",
        reverse("creator:route_edit", args=[pk, station_pk, route_pk]), condition,
    )


@login_required
@require_POST
def route_weight_remove(request, pk, station_pk, route_pk, condition_pk):
    story = owned_story(request, pk)
    editable_story(story)
    station = get_object_or_404(StoryStation, pk=station_pk, story=story)
    route = get_object_or_404(AutomaticRoute, pk=route_pk, station=station)
    get_object_or_404(AutomaticRouteWeight, pk=condition_pk, route=route).delete()
    return redirect("creator:route_edit", pk=pk, station_pk=station_pk, route_pk=route_pk)


@login_required
@require_POST
def adventure_publish(request, pk):
    story = owned_story(request, pk)
    action = request.POST.get("action")
    if action == "unpublish":
        story.is_active = False
        story.save(update_fields=["is_active", "updated_at"])
        messages.success(request, "Story unpublished. Existing sessions remain available.")
    elif action == "publish":
        issues = story_readiness(story)
        if issues:
            for issue in issues:
                messages.error(request, issue)
        else:
            story.is_active = True
            story.save(update_fields=["is_active", "updated_at"])
            messages.success(request, "Story published for game setup.")
    else:
        raise Http404("Unknown publishing action.")
    return redirect("creator:edit", kind="adventure", pk=pk)
