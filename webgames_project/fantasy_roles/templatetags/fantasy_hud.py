from pathlib import Path

from django import template

register = template.Library()
HUD = "fantasy_roles/img/icons/hud"
ROOT = Path(__file__).resolve().parents[1] / "static" / HUD / "dungeons"
# Index the installed packs once, rather than probing disk for every stat on every poll.
PACKS = {
    folder.name: {icon.stem for icon in folder.glob("*.png")}
    for folder in ROOT.glob("*") if folder.is_dir()
}

# Canonical pack key: (shared filename stem, accessible label).
ICONS = {
    "life": ("life", "Life"),
    "attack": ("attack", "Attack"),
    "ap": ("ap", "Action points"),
    "inventory": ("inventory", "Inventory"),
    "crown": ("crown", "Party master"),
    "difficulty": ("difficulty", "Difficulty"),
    "game_over": ("gameOver_icon", "Game over"),
    "map": ("map_icon", "Map"),
    "log": ("log_icon", "Log"),
    "basic_attack": ("b_attack_icon", "Basic attack"),
    "skill": ("skill_icon", "Skill"),
    "roll_action": ("roll_action", "Roll action"),
    "pass_turn": ("pass_turn", "Pass turn"),
    "use": ("use", "Use item"),
    "trap": ("trap_icon", "Trap room"),
    "combat": ("combat_icon", "Combat room"),
    "treasure": ("treasure_icon", "Treasure room"),
}
ALIASES = {
    "boss_hp": "life", "boss_life": "life", "gameOver": "game_over",
    "dungeon_map": "map", "party_log": "log", "basic_action": "basic_attack",
    "b_attack": "basic_attack", "skills": "skill", "roll": "roll_action",
    "pass": "pass_turn", "use_item": "use", "trap_room": "trap",
    "combat_room": "combat", "treasure_room": "treasure",
}


@register.simple_tag
def fantasy_hud_icon(name, slug):
    key = ALIASES.get(name, name)
    if key not in ICONS:
        return None
    shared, label = ICONS[key]
    if name in ("boss_hp", "boss_life"):
        label = "Boss life"
    stem = f"dungeons/{slug}/{key}" if key in PACKS.get(slug, ()) else shared
    return {"path": f"{HUD}/{stem}.png", "label": label}
