"""Validates the story data in data/*.json against what the engine supports.

Run this after editing the story: it catches broken links, typos in item or
enemy names, and mechanics the engine would silently ignore.
"""

import unittest

from engine.game import GameEngine
from engine.handlers.base import GAME_OVER
from engine.handlers.checks import evaluate_template
from engine.utils import dice_sides, match_roll, roll_spec
from models.character import STARTING_INVENTORY
from tests.helpers import ENEMIES, ITEMS, PAGES

ENGINE = GameEngine(PAGES, ENEMIES, ITEMS)

COMBAT_RULES = {
    "player_attack_modifier",
    "enemy_extra_damage",
    "enemy_extra_damage_on_roll",
    "escape_unconditional",
    "escape_after_rounds",
    "escape_after",
    "max_rounds",
}
DICE_GAME_RULES = {"game_type", "stake", "opponents", "max_plays", "wager"}

# Items the story checks for that no page currently hands out. Listed so new
# typos are caught; remove an entry once the item becomes obtainable.
KNOWN_UNOBTAINABLE = {"shield", "bunch of flowers"}


def page_links(page):
    """Every page id a page can send the player to."""
    links = []
    if "next" in page:
        links.append(page["next"])
    for target in page.get("choices", {}).values():
        links.append(target["next"] if isinstance(target, dict) else target)
    links.extend(page.get("outcomes", {}).values())
    rules = page.get("rules", {})
    if "escape_unconditional" in rules:
        links.append(rules["escape_unconditional"])
    for key in ("escape_after_rounds", "escape_after"):
        if key in rules:
            links.append(rules[key]["page"])
    return links


def page_effects(page):
    """Every effects dict on a page."""
    found = [page[k] for k in ("effects", "effect_template") if k in page]
    for target in page.get("choices", {}).values():
        if isinstance(target, dict) and "effect" in target:
            found.append(target["effect"])
    return found


def page_requirements(page):
    """Every requirement dict on a page, in the engine's {"item": ...} form."""
    reqs = []
    if page.get("type") == "condition_item":
        reqs.append(page["check"])
    if page.get("type") == "condition_item_any":
        reqs.extend(page["checks"])
    if page.get("type") == "condition_multi":
        reqs.extend({c["type"]: c["value"]} for c in page["checks"])
    for target in page.get("choices", {}).values():
        if isinstance(target, dict) and "requires" in target:
            reqs.append(target["requires"])
    return reqs


def obtainable_items():
    items = {i.lower() for i in STARTING_INVENTORY}
    for page in PAGES.values():
        if page.get("type") in ("shop", "shop_multi"):
            items.update(i.lower() for i in page["items"])
        for effects in page_effects(page):
            items.update(i.lower() for i in effects.get("add_items", []))
    return items


class StoryDataTest(unittest.TestCase):
    def assertNoProblems(self, problems):
        self.assertEqual(problems, [], "\n" + "\n".join(map(str, problems)))

    def test_start_page_exists(self):
        self.assertIn("1", PAGES)

    def test_every_page_type_has_a_handler(self):
        self.assertNoProblems(
            [
                (pid, p.get("type"))
                for pid, p in PAGES.items()
                if p.get("type", "choice") not in ENGINE.page_handlers
            ]
        )

    def test_all_links_resolve(self):
        problems = []
        for pid, page in PAGES.items():
            for target in page_links(page):
                if not isinstance(target, str) or (target not in PAGES and target != GAME_OVER):
                    problems.append((pid, target))
        self.assertNoProblems(problems)

    def test_enemy_references_exist(self):
        problems = []
        for pid, page in PAGES.items():
            ids = list(page.get("enemies", [])) + list(page.get("encounters", {}).values())
            if "escape_after" in page.get("rules", {}):
                ids.append(page["rules"]["escape_after"]["enemy"])
            if page.get("type") == "condition_combat":
                ids.append(page["check"]["last_enemy_fought"])
            problems.extend((pid, eid) for eid in ids if eid not in ENEMIES)
        self.assertNoProblems(problems)

    def test_enemy_stats_valid(self):
        self.assertNoProblems(
            [
                (eid, e)
                for eid, e in ENEMIES.items()
                if set(e) != {"name", "skill", "stamina"} or e["skill"] <= 0 or e["stamina"] <= 0
            ]
        )

    def test_effect_keys_are_supported(self):
        problems = []
        for pid, page in PAGES.items():
            for effects in page_effects(page):
                problems.extend((pid, k) for k in effects if k not in GameEngine.EFFECT_KEYS)
                for key in ("give_items",):
                    if key in effects and not ({"category", "items"} & set(effects[key])):
                        problems.append((pid, key, "needs 'category' or 'items'"))
                cats = [effects.get("lose_category"), effects.get("give_items", {}).get("category")]
                problems.extend((pid, c) for c in cats if c and c not in ITEMS["categories"])
        self.assertNoProblems(problems)

    def test_rules_are_supported(self):
        problems = []
        for pid, page in PAGES.items():
            allowed = DICE_GAME_RULES if page.get("type") == "dice_game" else COMBAT_RULES
            problems.extend((pid, k) for k in page.get("rules", {}) if k not in allowed)
        self.assertNoProblems(problems)

    def test_combat_outcomes(self):
        problems = []
        for pid, page in PAGES.items():
            if page.get("type") in ("combat", "multi_combat", "random_encounter"):
                needed = (
                    {"lose", "win_fast", "win_slow"}
                    if "max_rounds" in page.get("rules", {})
                    else {"lose", "win"}
                )
                if set(page["outcomes"]) != needed:
                    problems.append((pid, sorted(page["outcomes"])))
                if page.get("type") != "random_encounter" and not page.get("enemies"):
                    problems.append((pid, "no enemies"))
        self.assertNoProblems(problems)

    def test_test_outcomes(self):
        expected = {
            "luck_test": {"lucky", "unlucky"},
            "skill_test": {"success", "failure"},
            "luck_test_double": {
                "lucky_lucky",
                "lucky_unlucky",
                "unlucky_lucky",
                "unlucky_unlucky",
            },
        }
        for cond in (
            "condition_item",
            "condition_item_any",
            "condition_multi",
            "condition_gold",
            "condition_combat",
        ):
            expected[cond] = {"success", "failure"}
        self.assertNoProblems(
            [
                (pid, sorted(p["outcomes"]))
                for pid, p in PAGES.items()
                if p.get("type") in expected and set(p["outcomes"]) != expected[p["type"]]
            ]
        )

    def test_roll_tables_cover_every_result(self):
        problems = []
        for pid, page in PAGES.items():
            table = (
                page.get("encounters")
                if page.get("type") == "random_encounter"
                else (page.get("outcomes") if page.get("type") == "random_test" else None)
            )
            if table is None:
                continue
            low, high = dice_sides(page.get("dice_roll", "1d6"))
            problems.extend(
                (pid, roll) for roll in range(low, high + 1) if match_roll(table, roll) is None
            )
        self.assertNoProblems(problems)

    def test_effect_templates_evaluate(self):
        for pid, page in PAGES.items():
            for key, value in page.get("effect_template", {}).items():
                with self.subTest(page=pid, key=key):
                    self.assertIsInstance(
                        evaluate_template(value, roll_spec(page.get("dice_roll", "1d6"))), int
                    )

    def test_requirements_are_valid(self):
        problems = []
        for pid, page in PAGES.items():
            for req in page_requirements(page):
                kinds = {"item", "category", "gold", "provisions"} & set(req)
                if len(kinds) != 1:
                    problems.append((pid, req))
                elif "category" in req and req["category"] not in ITEMS["categories"]:
                    problems.append((pid, "unknown category", req["category"]))
        self.assertNoProblems(problems)

    def test_referenced_items_are_obtainable(self):
        """Catches item-name typos such as 'Black Pearls' vs 'Six Black Pearls'."""
        obtainable = obtainable_items()
        referenced = []
        for pid, page in PAGES.items():
            referenced.extend((pid, r["item"]) for r in page_requirements(page) if "item" in r)
            for effects in page_effects(page):
                referenced.extend((pid, i) for i in effects.get("remove_items", []))
                referenced.extend((pid, i) for i in effects.get("give_items", {}).get("items", []))
        for category, members in ITEMS["categories"].items():
            referenced.extend((f"items.json:{category}", i) for i in members)
        for key in ("attack_bonus", "heal_after_battle"):
            referenced.extend((f"items.json:{key}", i) for i in ITEMS.get(key, {}))

        self.assertNoProblems(
            [
                (pid, item)
                for pid, item in referenced
                if item.lower() not in obtainable and item.lower() not in KNOWN_UNOBTAINABLE
            ]
        )


if __name__ == "__main__":
    unittest.main()
