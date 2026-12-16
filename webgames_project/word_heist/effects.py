"""Snapshotted special spaces and match-local effects, written under the match lock."""

import random

from django.core.exceptions import ValidationError
from django.utils import timezone

from .models import GameplayMode, HeistFeature
from .rules import CREWS, GameError, coordinate

LOCKDOWN = "SECURITY_LOCKDOWN"
BLACKOUT = "SECURITY_BLACKOUT"
CIPHER = "CRACKED_CIPHER"
FORTUNE = "FORTUNES_FAVOR"
TRANSFER = "TREASURE_TRANSFER"
SHUFFLE = "CROWN_SHUFFLE"
ESCAPE = "THE_GREAT_ESCAPE"
INSIDE = "INSIDE_INFORMATION"
KEY = "SKELETON_KEY"
TEMPORARY = {LOCKDOWN, BLACKOUT, CIPHER, FORTUNE}
GLOBAL = TEMPORARY | {TRANSFER, SHUFFLE, ESCAPE}
SUPPLIES = {INSIDE, KEY}

MODE_CARDS = (
    (GameplayMode.CLASSIC, "♛", "The original crown race, without special spaces."),
    (GameplayMode.FIXED, "⚡", "Inspect the known events and plan where to land."),
    (GameplayMode.MYSTERY, "?", "A successful landing draws a surprise global event."),
    (GameplayMode.SUPPLY, "⚿", "Collect single-use abilities for your crew."),
)


def feature_data(feature):
    return {
        "code": feature.code, "name": feature.name, "description": feature.description,
        "flavor": feature.flavor, "icon": feature.icon, "duration": feature.duration,
        "value": feature.value, "artwork": feature.artwork.url if feature.artwork else "",
    }


def snapshot(board, mode, disabled):
    if mode not in GameplayMode.values:
        raise GameError("Choose a valid gameplay mode.")
    if mode == GameplayMode.CLASSIC:
        return {"mode": mode, "features": {}, "spaces": {}}
    codes = SUPPLIES if mode == GameplayMode.SUPPLY else GLOBAL
    placements = board.special_spaces.filter(mode=mode).select_related("feature")
    if mode != GameplayMode.MYSTERY:
        codes = codes.intersection(placements.values_list("feature__code", flat=True))
    pool = {
        item.code: feature_data(item) for item in
        HeistFeature.objects.filter(code__in=codes, is_active=True).exclude(code__in=disabled)
    }
    for code, feature in pool.items():
        if (code in TEMPORARY) != (feature["duration"] > 0) or feature["value"] < 1:
            raise GameError(f"Check duration and parameters for {feature['name']}.")
    spaces = {}
    for space in placements:
        try:
            space.clean()
        except ValidationError as error:
            raise GameError(error.messages[0]) from error
        code = space.feature.code if space.feature_id else ""
        if mode == GameplayMode.MYSTERY or code in pool:
            spaces[f"{space.row},{space.column}"] = code
    if not pool or not spaces:
        raise GameError("Select at least one eligible feature on this board.")
    return {"mode": mode, "features": pool, "spaces": spaces}


def log(turn, code, action, **details):
    return turn.match.events.create(
        turn=turn, code=code, action=action[:60],
        details={"crew": str(turn.crew), "crew_id": turn.crew_id,
                 "participant_id": turn.member.participant_id, **details},
    )


def active(match):
    return match.special_state.get("active") or {}


def applied(turn):
    effect = active(turn.match)
    if effect and effect["remaining"][turn.crew.side] > 0:
        return effect["feature"]
    return {}


def movement_allowance(dice, feature):
    if feature.get("code") == LOCKDOWN:
        return min(dice, feature["value"])
    if feature.get("code") == BLACKOUT:
        return dice + feature["value"]
    return dice


def direction_axis(axis, feature):
    if feature.get("code") == CIPHER:
        return {"vertical": "horizontal", "horizontal": "vertical"}[axis]
    return axis


def save_state(turn):
    turn.match.save(update_fields=["special_state"])


def inventory(match, side):
    return match.special_state.get("supplies", {}).get(str(side), {})


def consume(turn, config, code):
    supplies = inventory(turn.match, turn.crew.side)
    if supplies.get(code, 0) < 1:
        raise GameError("Your crew does not have that ability.")
    supplies[code] -= 1
    save_state(turn)
    feature = config["features"][code]
    log(turn, "CREW_ABILITY_USED", f"Used {feature['name']}", feature=feature,
        remaining=supplies[code])


def landing(turn, config):
    state = turn.match.special_state
    key = ",".join(map(str, turn.destination))
    spaces = config.get("spaces", {})
    if key not in spaces or state.get("disabled") or key in state.get("consumed", {}) or active(turn.match):
        return
    code = spaces[key]
    if config["mode"] == GameplayMode.SUPPLY:
        feature = config["features"][code]
        supplies = state.setdefault("supplies", {}).setdefault(str(turn.crew.side), {})
        supplies[code] = supplies.get(code, 0) + feature["value"]
        log(turn, "SUPPLY_COLLECTED", f"Collected {feature['name']}", feature=feature,
            audience=turn.crew_id, uses=feature["value"])
    else:
        feature = activate_global(turn, config, code)
        if feature is None:
            return
    state.setdefault("consumed", {})[key] = {
        "feature": feature["code"], "crew": turn.crew_id, "turn": turn.pk,
        "at": timezone.now().isoformat(),
    }
    log(turn, "SPECIAL_SPACE_CONSUMED", "Special space consumed", space=key, feature=feature["code"])
    save_state(turn)


def empty_squares(config, occupied):
    reserved = set(map(tuple, occupied))
    reserved.update(map(tuple, config["starts"]))
    reserved.update(tuple(map(int, key.split(","))) for key in config.get("spaces", {}))
    return [(row, col) for row in range(config["height"]) for col in range(config["width"])
            if (row, col) not in reserved]


def transfer_candidates(turn, config):
    treasures = list(turn.match.treasures.all())
    occupied = [crew.position for crew in turn.match.crews.all()]
    occupied.extend((treasure.row, treasure.column) for treasure in treasures)
    empty = empty_squares(config, occupied)
    return [treasure for treasure in treasures if treasure.owner_id is None], empty


def instant_options(turn, config):
    options = {}
    if {TRANSFER, SHUFFLE} & config["features"].keys():
        treasures, empty = transfer_candidates(turn, config)
        if TRANSFER in config["features"] and treasures and empty:
            options[TRANSFER] = (treasures, empty)
        if SHUFFLE in config["features"] and treasures and len(empty) >= len(treasures):
            options[SHUFFLE] = (treasures, empty)
    if ESCAPE in config["features"]:
        crews = list(turn.match.crews.all())
        if crews[0].position != crews[1].position:
            options[ESCAPE] = crews
    return options


def choose_event(turn, config, fixed_code, options):
    eligible = (TEMPORARY | options.keys()) & config["features"].keys()
    if fixed_code:
        return fixed_code if fixed_code in eligible else None
    previous = set(turn.match.special_state.get("drawn", []))
    fresh = eligible - previous
    if not eligible:
        return None
    chosen = random.choice(sorted(fresh or eligible))
    turn.match.special_state["drawn"] = sorted((previous if fresh else set()) | {chosen})
    log(turn, "MYSTERY_EVENT_DRAWN", "Mystery event drawn", feature=chosen)
    return chosen


def activate_global(turn, config, fixed_code):
    options = instant_options(turn, config)
    code = choose_event(turn, config, fixed_code, options)
    if code is None:
        log(turn, "GLOBAL_EVENT_UNAVAILABLE", "Event unavailable", feature_code=fixed_code,
            notice="No eligible treasure, destination, or unequal crew positions for this event.")
        return None
    feature = config["features"][code]
    details = {}
    if code == TRANSFER:
        details = relocate_treasure(turn, options[code])
    elif code == SHUFFLE:
        details = shuffle_crowns(turn, options[code])
    elif code == ESCAPE:
        details = swap_crews(turn, options[code])
    else:
        turn.match.special_state["active"] = {
            "feature": feature, "remaining": [feature["duration"]] * len(CREWS), "turn": turn.pk,
        }
    log(turn, "GLOBAL_EVENT_ACTIVATED", f"Activated {feature['name']}", feature=feature, **details)
    return feature


def relocate_treasure(turn, options):
    treasures, empty = options
    treasure = random.choice(treasures)
    old = (treasure.row, treasure.column)
    new = random.choice(empty)
    treasure.origin = treasure.origin or list(old)
    treasure.row, treasure.column = new
    treasure.save(update_fields=["row", "column", "origin"])
    details = {"previous": coordinate(old), "location": coordinate(new),
               "notice": f"Crown moved from {coordinate(old)} to {coordinate(new)}."}
    log(turn, "TREASURE_RELOCATED", "Crown relocated", **details)
    return details


def shuffle_crowns(turn, options):
    treasures, empty = options
    moves = []
    for treasure, destination in zip(treasures, random.sample(empty, len(treasures)), strict=True):
        previous = (treasure.row, treasure.column)
        treasure.origin = treasure.origin or list(previous)
        treasure.row, treasure.column = destination
        treasure.save(update_fields=["row", "column", "origin"])
        moves.append({"previous": coordinate(previous), "location": coordinate(destination)})
    return {"moves": moves, "notice": "All unclaimed crowns moved to new squares."}


def swap_crews(turn, crews):
    first, second = crews
    previous = {str(crew): coordinate(crew.position) for crew in crews}
    first.position, second.position = second.position, first.position
    for crew in crews:
        crew.save(update_fields=["position"])
    details = {"previous": previous, "positions": {str(crew): coordinate(crew.position) for crew in crews},
               "notice": "Both crew tokens exchanged positions."}
    log(turn, "CREW_POSITIONS_SWAPPED", "Crew positions swapped", **details)
    return details


def finish_turn(turn, *, ending=False):
    effect = active(turn.match)
    if not effect:
        return
    if effect["turn"] != turn.pk and effect["remaining"][turn.crew.side]:
        effect["remaining"][turn.crew.side] -= 1
        log(turn, "GLOBAL_EVENT_APPLIED", "Affected turn completed", feature=effect["feature"],
            remaining=list(effect["remaining"]), dice=turn.dice_results, allowance=turn.allowance,
            axis=turn.axis)
    if ending or not any(effect["remaining"]):
        expire(turn)
    else:
        save_state(turn)


def expire(turn):
    effect = turn.match.special_state.pop("active", None)
    if effect:
        log(turn, "GLOBAL_EVENT_EXPIRED", f"{effect['feature']['name']} expired", feature=effect["feature"])
        save_state(turn)


def teacher_control(turn, action):
    if action == "cancel_effect":
        effect = turn.match.special_state.pop("active", None)
        if not effect:
            raise GameError("There is no active event to cancel.")
        log(turn, "GLOBAL_EVENT_CANCELLED", "Teacher cancelled the event", feature=effect["feature"])
    else:
        if turn.match.special_state.get("disabled"):
            raise GameError("Special spaces are already disabled.")
        turn.match.special_state["disabled"] = True
        log(turn, "SPECIAL_SPACES_DISABLED", "Teacher disabled special spaces")
    save_state(turn)
