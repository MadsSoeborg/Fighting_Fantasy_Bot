import json
import os
import tempfile
import unittest

from engine.storage import SaveManager
from engine.utils import match_roll, safe_arithmetic, roll_spec, dice_sides
from models.character import Character
from tests.helpers import make_character


class CharacterTest(unittest.TestCase):

    def test_new_character_stats_in_range(self):
        for _ in range(50):
            c = Character("Hero")
            self.assertTrue(7 <= c.skill <= 12)
            self.assertTrue(14 <= c.stamina <= 24)
            self.assertTrue(7 <= c.luck <= 12)
            self.assertEqual(c.inventory, ["Sword", "Leather Armour", "Backpack"])

    def test_stats_clamped_to_initial_and_zero(self):
        c = make_character(stamina=18)
        summary = c.apply_effects({"stamina": 5})
        self.assertEqual(c.stamina, 20)
        self.assertIn("+2 STAMINA", summary)
        c.apply_effects({"skill": -50})
        self.assertEqual(c.skill, 0)

    def test_gold_effects(self):
        c = make_character(gold=7)
        c.apply_effects({"gold": -10})
        self.assertEqual(c.gold, 0)
        c.gold = 7
        c.apply_effects({"gold_cap": 1})
        self.assertEqual(c.gold, 1)
        c.apply_effects({"gold": "set_to_0"})
        self.assertEqual(c.gold, 0)

    def test_provisions_effect(self):
        c = make_character(provisions=3)
        c.apply_effects({"provisions": -2})
        self.assertEqual(c.provisions, 1)
        c.apply_effects({"provisions": -99})
        self.assertEqual(c.provisions, 0)

    def test_items_are_case_insensitive(self):
        c = make_character()
        self.assertTrue(c.has_item("sword"))
        c.apply_effects({"remove_items": ["SWORD"], "add_items": ["Lantern"]})
        self.assertFalse(c.has_item("Sword"))
        self.assertTrue(c.has_item("lantern"))

    def test_eat_provision(self):
        c = make_character(stamina=10, provisions=1)
        c.eat_provision()
        self.assertEqual((c.stamina, c.provisions), (14, 0))
        self.assertIn("no provisions", c.eat_provision())

    def test_luck_test_costs_a_point(self):
        c = make_character(luck=5)
        c.test_luck()
        self.assertEqual(c.luck, 4)

    def test_to_dict_is_a_copy(self):
        c = make_character()
        data = c.to_dict()
        data["inventory"].append("Hacked")
        data["gold"] = 999
        self.assertFalse(c.has_item("Hacked"))
        self.assertEqual(c.gold, 10)

    def test_old_saves_get_new_fields(self):
        data = make_character().to_dict()
        del data["last_enemy_fought"]
        restored = Character.from_dict(data)
        self.assertIsNone(restored.last_enemy_fought)
        self.assertEqual(restored.skill, 10)


class SaveManagerTest(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = os.path.join(tmp.name, "nested", "characters.json")
        self.manager = SaveManager(self.path)

    def test_round_trip_and_delete(self):
        c = make_character(current_location="42")
        self.manager.save_character(c)
        loaded = self.manager.load_character(c.user_id)
        self.assertEqual(loaded.to_dict(), c.to_dict())
        self.assertTrue(self.manager.delete_character(c.user_id))
        self.assertIsNone(self.manager.load_character(c.user_id))
        self.assertFalse(self.manager.delete_character(c.user_id))

    def test_no_temp_files_left_behind(self):
        self.manager.save_character(make_character())
        self.assertEqual(os.listdir(os.path.dirname(self.path)), ["characters.json"])

    def test_corrupt_file_is_treated_as_empty(self):
        os.makedirs(os.path.dirname(self.path))
        with open(self.path, "w") as f:
            f.write("{not json")
        self.assertIsNone(self.manager.load_character("local_player"))
        self.manager.save_character(make_character())
        with open(self.path) as f:
            self.assertIn("local_player", json.load(f))


class UtilsTest(unittest.TestCase):

    def test_safe_arithmetic(self):
        self.assertEqual(safe_arithmetic("-4*3"), -12)
        self.assertEqual(safe_arithmetic("5"), 5)
        for bad in ("__import__('os')", "a + 1", "2 ** 100", "1.5"):
            with self.assertRaises(ValueError):
                safe_arithmetic(bad)

    def test_match_roll(self):
        table = {"1": "a", "2-6": "b"}
        self.assertEqual(match_roll(table, 1), "a")
        self.assertEqual(match_roll(table, 4), "b")
        self.assertIsNone(match_roll(table, 7))

    def test_dice(self):
        self.assertEqual(dice_sides("2d6"), (2, 12))
        for _ in range(50):
            self.assertTrue(1 <= roll_spec("1d6") <= 6)
        with self.assertRaises(ValueError):
            roll_spec("banana")


if __name__ == "__main__":
    unittest.main()
