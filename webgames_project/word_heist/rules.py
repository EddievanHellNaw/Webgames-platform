CREWS = ("Crimson Ravens", "Emerald Foxes")
CREW_SIZES = ((1, "Duel"), (2, "Duo Heist"), (3, "Crew Heist"))
DIRECTIONS = ((-1, 0, "North"), (1, 0, "South"), (0, -1, "West"), (0, 1, "East"))


class GameError(ValueError):
    pass


def coordinate(position):
    row, column = position
    label = ""
    column += 1
    while column:
        column, letter = divmod(column - 1, 26)
        label = chr(65 + letter) + label
    return f"{label}{row + 1}"


def destinations(start, roll, width, height):
    row, column = start
    legal = {}
    for dr, dc, direction in DIRECTIONS:
        for distance in range(1, roll + 1):
            target = row + dr * distance, column + dc * distance
            if not (0 <= target[0] < height and 0 <= target[1] < width):
                break
            legal[target] = direction, distance
    return legal


def normalize(answer):
    return " ".join(answer.casefold().split())
