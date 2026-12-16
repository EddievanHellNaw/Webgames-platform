from django.contrib.staticfiles import finders
from django.template.loader import render_to_string
from django.test import SimpleTestCase
from PIL import Image

from .templatetags.fantasy_hud import ICONS


class DungeonHudTests(SimpleTestCase):
    template = "fantasy_roles/partials/_png_icon.html"

    def test_installed_packs(self):
        for slug in (
            "castle-of-the-madman", "corrupted-palace", "dr-krankens-twisted-lab",
            "eternal-maze", "minds-prison", "volcanic-manor",
        ):
            for key in ICONS:
                with self.subTest(slug=slug, key=key):
                    path = f"fantasy_roles/img/icons/hud/dungeons/{slug}/{key}.png"
                    html = render_to_string(self.template, {
                        "run": {"dungeon": {"slug": slug}}, "name": key,
                    })
                    self.assertIn(path, html)
                    with Image.open(finders.find(path)) as image:
                        image.verify()

    def test_room_alias_and_shared_fallback(self):
        context = {"name": "combat_room", "run": {"dungeon": {"slug": "eternal-maze"}}}
        self.assertIn("eternal-maze/combat.png", render_to_string(self.template, context))
        for extra in ({}, {"run": {"dungeon": {"slug": "custom"}}}):
            html = render_to_string(self.template, {"name": "basic_attack", **extra})
            self.assertIn("hud/b_attack_icon.png", html)
