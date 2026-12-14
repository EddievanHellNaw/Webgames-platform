"""Writing prompts and consecutive-response checks for Fantasy Roles."""

import re

from .models import BossActionLog, RoomAttempt


def normalized_sentences(response):
    """Compare sentence text without case, spacing, or trailing punctuation."""
    return {
        normalized
        for sentence in re.split(r"[.!?;\n]+", response or "")
        if (normalized := " ".join(
            re.sub(r"[^\w]+", " ", sentence.casefold()).split()
        ))
    }


def previous_authored_response(character):
    """The latest written room or boss action by this character, if any."""
    room_attempt = (
        RoomAttempt.objects.filter(character=character)
        .exclude(production_response="")
        .order_by("-created_at", "-pk")
        .only("created_at", "production_response")
        .first()
    )
    boss_action = (
        BossActionLog.objects.filter(
            character=character, actor_type=BossActionLog.ActorType.PLAYER,
        )
        .exclude(production_response="")
        .order_by("-created_at", "-pk")
        .only("created_at", "production_response")
        .first()
    )
    if room_attempt and boss_action:
        return (
            room_attempt.production_response
            if room_attempt.created_at >= boss_action.created_at
            else boss_action.production_response
        )
    if room_attempt:
        return room_attempt.production_response
    if boss_action:
        return boss_action.production_response
    return ""


def repeats_previous_sentence(character, response):
    """Check only adjacent authored submissions; don't ban old phrases forever."""
    previous = previous_authored_response(character)
    return bool(
        previous
        and normalized_sentences(response) & normalized_sentences(previous)
    )
