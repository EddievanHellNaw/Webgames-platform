"""Project classroom influence from crowns already captured in each match."""

from collections import Counter

from .rules import CREWS, coordinate

INFLUENCE_REACH = 4


def influence_tile(row, column, crowns, votes, match_count):
    """Give nearby squares discrete, additive influence from captured crowns."""
    strength = [0] * len(CREWS)
    for crown in crowns:
        distance = abs(crown[0] - row) + abs(crown[1] - column)
        weight = max(0, INFLUENCE_REACH - distance)
        for side in range(len(CREWS)):
            strength[side] += weight * votes[crown, side]
    scale = INFLUENCE_REACH * max(1, match_count)
    return {
        "crown": (row, column) in crowns,
        "ravens": min(100, round(100 * strength[0] / scale)),
        "foxes": min(100, round(100 * strength[1] / scale)),
    }


def dominion_map(config, match_count, captures, positions=None):
    crowns = set(map(tuple, config["treasures"] if positions is None else positions))
    votes = Counter(((row, col), side) for row, col, side in captures)
    possible_captures = max(1, len(config["treasures"]) * match_count)
    scores = []
    for side, name in enumerate(CREWS):
        captured = sum(votes[crown, side] for crown in crowns)
        scores.append({
            "name": name, "side": side, "crowns": captured,
            "influence": round(100 * captured / possible_captures, 1),
        })
    return {
        "width": config["width"],
        "scores": scores,
        "tiles": [
            influence_tile(row, column, crowns, votes, match_count)
            for row in range(config["height"]) for column in range(config["width"])
        ],
        "crowns": [
            {"coordinate": coordinate((row, col)), "row": row, "column": col,
             "ravens": votes[(row, col), 0], "foxes": votes[(row, col), 1]}
            for row, col in sorted(crowns)
        ],
    }
