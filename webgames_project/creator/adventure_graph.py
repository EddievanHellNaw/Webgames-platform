"""Read-only projection of an authored Adventure's playable connections."""

from django.db.models import Prefetch

from choose_adventure.models import AutomaticRoute, StoryChoice, StoryStation


OUTCOME_SCORES = {
    "containment": "Containment", "humanity": "Humanity", "knowledge": "Knowledge",
}
GENRE_SCORES = {
    "sci_fi": "Sci-fi", "cyberpunk": "Cyberpunk", "bio_horror": "Bio-horror",
}
BUILTIN_SCORES = OUTCOME_SCORES | GENRE_SCORES


def bounds(label, minimum, maximum):
    result = []
    if minimum is not None:
        result.append(f"{label} ≥ {minimum}")
    if maximum is not None:
        result.append(f"{label} ≤ {maximum}")
    return result


def eligibility(edge, dominant_genre):
    conditions = []
    scores = set()
    for score, label in OUTCOME_SCORES.items():
        limits = bounds(label, getattr(edge, f"min_{score}"), getattr(edge, f"max_{score}", None))
        if limits:
            scores.add(score)
            conditions.extend(limits)
    if dominant_genre:
        conditions.append(f"Dominant genre: {dominant_genre}")
        scores.update(GENRE_SCORES)
    if edge.required_flags:
        conditions.append(f"Requires flags: {', '.join(edge.required_flags)}")
    if edge.forbidden_flags:
        conditions.append(f"Blocked by flags: {', '.join(edge.forbidden_flags)}")
    return conditions, scores


def choice_edge(choice):
    conditions, scores = eligibility(choice, choice.get_required_dominant_genre_display())
    deltas = {
        score: delta for score in BUILTIN_SCORES if (delta := getattr(choice, f"{score}_delta"))
    }
    scores.update(deltas)
    changes = [
        f"{BUILTIN_SCORES[score]} {delta:+d}" for score, delta in deltas.items()
    ]
    effects = list(choice.weight_effects.all())
    changes.extend(f"{effect.weight.name} {effect.value:+d}" for effect in effects)
    if choice.set_flags:
        changes.append(f"Sets flags: {', '.join(choice.set_flags)}")
    return {
        "target": choice.next_station,
        "label": choice.text,
        "kind": "choice",
        "conditions": conditions,
        "changes": changes,
        "weights": [*sorted(scores), *(f"weight-{effect.weight_id}" for effect in effects)],
    }


def route_edge(route):
    thresholds = list(route.weight_conditions.all())
    conditions, scores = eligibility(route, route.get_dominant_genre_display())
    for threshold in thresholds:
        conditions.extend(bounds(threshold.weight.name, threshold.minimum, threshold.maximum))
    return {
        "target": route.target_station,
        "label": route.label or "Automatic route",
        "kind": "automatic",
        "priority": route.priority,
        "conditions": conditions,
        "weights": [*sorted(scores), *(f"weight-{threshold.weight_id}" for threshold in thresholds)],
    }


def story_graph(story):
    stations = story.stations.prefetch_related(
        Prefetch("choices", queryset=StoryChoice.objects.filter(
            is_active=True, next_station__story=story,
        ).select_related("next_station").prefetch_related("weight_effects__weight")),
        Prefetch("automatic_routes", queryset=AutomaticRoute.objects.filter(
            target_station__story=story,
        ).select_related("target_station").prefetch_related("weight_conditions__weight")),
    )
    nodes = []
    for station in stations:
        edges = []
        if station.advance_mode == StoryStation.AdvanceMode.CHOICE:
            edges = [choice_edge(choice) for choice in station.choices.all()]
        elif station.advance_mode == StoryStation.AdvanceMode.AUTO:
            edges = [route_edge(route) for route in station.automatic_routes.all()]
        nodes.append({"station": station, "edges": edges})
    return nodes
