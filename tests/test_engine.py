import contextlib
import random
import unittest
from unittest import mock

from engine.handlers.base import GAME_OVER
from tests.helpers import ENEMIES, PAGES, EngineTestCase, make_character


def fixed_rolls(*values):
    """Patch combat's 2d6 rolls to return the given sequence (player first, then enemies)."""
    return mock.patch("engine.handlers.combat.roll_dice", side_effect=list(values))


class GameLoopTest(EngineTestCase):
    def test_quit_from_choice_page_saves_and_returns(self):
        self.engine.save_character()
        with mock.patch("builtins.input", side_effect=["e", "q"]):
            self.engine.play()
        saved = self.engine.load_character()
        self.assertEqual(saved.current_location, "1")
        self.assertFalse(self.engine.running)

    def test_show_stats_with_and_without_character(self):
        with mock.patch("builtins.input", return_value=""):
            self.engine.show_stats()
            self.engine.save_character()
            self.engine.show_stats()
        self.assertIn("Tester's Stats", self.output.getvalue())

    def test_game_over_sentinel_ends_game_and_deletes_save(self):
        self.char.current_location = GAME_OVER
        self.engine.save_character()
        with mock.patch("builtins.input", return_value=""):
            self.engine.play()
        self.assertIsNone(self.engine.load_character())

    def test_death_ends_game(self):
        self.char.stamina = 1
        self.char.current_location = "343"  # lose 3 STAMINA
        self.engine.save_character()
        with mock.patch("builtins.input", return_value=""):
            self.engine.play()
        self.assertIsNone(self.engine.load_character())
        self.assertIn("You have died", self.output.getvalue())


class PageHandlerTest(EngineTestCase):
    def test_auto_page_applies_effects(self):
        self.char.gold = 8
        self.assertEqual(self.run_page("109", [""]), "151")
        self.assertEqual(self.char.gold, 3)

    def test_random_effect_uses_template(self):
        with mock.patch("engine.handlers.checks.roll_spec", return_value=3):
            self.run_page("137", ["", ""])
        self.assertEqual(self.char.stamina, 20 - 9)

    def test_random_test_game_over_outcome(self):
        with mock.patch("engine.handlers.checks.roll_spec", return_value=1):
            self.assertEqual(self.run_page("223", ["", ""]), GAME_OVER)
        with mock.patch("engine.handlers.checks.roll_spec", return_value=5):
            self.assertEqual(self.run_page("223", ["", ""]), "223_success")

    def test_endgame_condition_accepts_six_black_pearls(self):
        for item in ("Hag's Hair", "Six Black Pearls", "Lotus Flower", "Unicorn Tattoo"):
            self.char.add_item(item)
        self.assertEqual(self.run_page("108_condition"), "201")
        self.assertEqual(self.run_page("156_condition"), "201")

    def test_condition_combat_matches_enemy_id(self):
        self.char.last_enemy_fought = "wandering_ape_man"
        self.assertEqual(self.run_page("138"), "312")
        self.char.last_enemy_fought = "wandering_orc"
        self.assertEqual(self.run_page("138"), "283")

    def test_silver_category_condition(self):
        self.assertEqual(self.run_page("53_condition"), "39")
        self.char.add_item("Silver Spoon")
        self.assertEqual(self.run_page("53_condition"), "328")

    def test_give_items_lets_player_choose(self):
        self.char.add_item("Silver Spoon")
        self.char.add_item("Silver Flute")
        self.run_page("328", ["2", ""])  # hand over the second listed silver item
        self.assertTrue(self.char.has_item("Silver Spoon"))
        self.assertFalse(self.char.has_item("Silver Flute"))
        self.assertEqual(self.char.gold, 12)

    def test_lose_category_removes_all_silver(self):
        self.char.add_item("Silver Spoon")
        self.char.add_item("Silver Arrow")
        self.run_page("343", [""])
        self.assertFalse(self.char.has_item("Silver Spoon") or self.char.has_item("Silver Arrow"))
        self.assertTrue(self.char.has_item("Sword"))

    def test_transaction_requirements_and_cost(self):
        self.char.gold = 5
        # Can't afford gold option, lacks magic items, then gives up.
        self.assertEqual(self.run_page("248", ["1", "2", "3"]), "42")
        self.assertEqual(self.char.gold, 5)

        self.char.gold = 12
        self.assertEqual(self.run_page("248", ["1"]), "248_pay_gold")
        self.assertEqual(self.char.gold, 2)

    def test_shop_does_not_sell_duplicates(self):
        self.char.gold = 10
        self.run_page("52", ["2", "2", "6"])  # buy Climbing Rope twice, then leave
        self.assertEqual(self.char.gold, 8)
        self.assertEqual(self.char.current_location, "200")

    def test_pawn_shop_sells_items(self):
        self.char.add_item("Mirror")
        self.char.gold = 0
        self.run_page("354", ["1", ""])  # sell, then nothing left -> leave
        self.assertEqual(self.char.gold, 1)
        self.assertFalse(self.char.has_item("Mirror"))

    def test_high_roll_dice_game_pays_the_pot(self):
        self.char.gold = 10
        rolls = [12, 2, 2, 2]  # player wins once
        with mock.patch("engine.handlers.commerce.roll_dice", side_effect=rolls):
            self.run_page("206", ["y", "n", ""])
        self.assertEqual(self.char.gold, 10 + 6)  # pot of 8 minus own stake

    def test_hot_potato_never_makes_gold_negative(self):
        self.char.gold = 2
        with mock.patch("engine.handlers.commerce.roll_dice", return_value=1):
            self.run_page("378", ["", ""])
        self.assertEqual(self.char.gold, 0)


class CombatTest(EngineTestCase):
    def test_win_moves_to_win_page(self):
        # Pirate (SKILL 7, STAMINA 5) needs 3 wounds; decline luck tests.
        with fixed_rolls(12, 2, 12, 2, 12, 2):
            self.assertEqual(self.run_page("152", ["", "n", "", "n", "", "n", ""]), "20")

    def test_extra_enemy_damage_only_applies_to_player(self):
        # Blacksmith wounds you for 3 (red-hot bar); your wounds stay at 2.
        with fixed_rolls(2, 12), mock.patch("builtins.input", side_effect=["n"]):
            self.engine.handlers["combat"]._fight_round(
                1, [dict(name="Smith", skill=8, stamina=8, id="x")], None, PAGES["323"]["rules"]
            )
        self.assertEqual(self.char.stamina, 17)

    def test_escape_costs_a_wound(self):
        self.assertEqual(self.run_page("170", ["r", "n", ""]), "196")
        self.assertEqual(self.char.stamina, 18)

    def test_forced_escape_after_rounds(self):
        ogre_skill = ENEMIES["ogre_1"]["skill"]
        draw = [7, 7 + self.char.skill - ogre_skill]  # equal Attack Strengths
        with fixed_rolls(*(draw * 3)):  # three drawn rounds
            self.assertEqual(self.run_page("140", ["", "", "", ""]), "282")

    def test_max_rounds_fast_win(self):
        with fixed_rolls(*([12, 2] * 4)):  # City Guard STAMINA 7: four wounds
            self.assertEqual(self.run_page("10", ["", "n"] * 4 + [""]), "212")

    def test_multi_combat_only_damages_target(self):
        enemies = [dict(name="Twin", skill=4, stamina=4), dict(name="Twin", skill=4, stamina=4)]
        handler = self.engine.handlers["combat"]
        with fixed_rolls(12, 2, 2), mock.patch("builtins.input", return_value="n"):
            handler._fight_round(1, enemies, enemies[1], {})
        self.assertEqual([e["stamina"] for e in enemies], [4, 2])

    def test_magic_shield_bonus_and_healing_brooch(self):
        self.char.add_item("Magic Shield (+1 AS)")
        self.char.add_item("Silver Scorpion Brooch (Healing)")
        self.assertEqual(self.engine.attack_bonus(), 1)
        self.char.stamina = 10
        self.engine.handlers["combat"]._heal_after_battle()
        self.assertEqual(self.char.stamina, 11)

    def test_random_encounter_records_enemy(self):
        with (
            mock.patch("engine.handlers.checks.roll_spec", return_value=5),
            fixed_rolls(*([12, 2] * 4)),
        ):
            self.run_page("201_wander", [""] + ["", "n"] * 4 + [""])
        self.assertEqual(self.char.last_enemy_fought, "wandering_ape_man")
        self.assertEqual(self.char.current_location, "138")


class _OutOfInput(Exception):
    pass


class RandomPlaythroughTest(EngineTestCase):
    """Plays many games with random input to shake out crashes in any page handler."""

    in_memory_saves = True

    GAMES = 150
    MAX_INPUTS = 1500
    INPUTS = ("", "", "1", "1", "2", "2", "3", "4", "5", "6", "y", "n", "r", "e", "s", "0", "x")

    def _random_input(self, rng, visited):
        """An input() replacement that answers randomly and gives up after MAX_INPUTS."""
        calls = 0

        def fake_input(prompt=""):
            nonlocal calls
            calls += 1
            if calls > self.MAX_INPUTS:
                raise _OutOfInput
            visited.add(self.engine.character.current_location)
            return rng.choice(self.INPUTS)

        return fake_input

    def test_random_playthroughs_never_crash(self):
        visited = set()
        endings = 0
        for seed in range(self.GAMES):
            random.seed(seed)
            fake_input = self._random_input(random.Random(seed), visited)
            self.engine.character = make_character()
            self.engine.save_character()
            with self.subTest(seed=seed), mock.patch("builtins.input", side_effect=fake_input):
                with contextlib.suppress(_OutOfInput):
                    self.engine.play()
                endings += self.engine.game_ended
            output = self.output.getvalue()
            for marker in ("FATAL", "Unknown Page Type", "No outcome defined", "Unknown dice game"):
                self.assertNotIn(marker, output, f"seed {seed}")
            self.output.seek(0)
            self.output.truncate()

        self.assertGreater(endings, self.GAMES // 2)
        self.assertGreater(len(visited), 100)


if __name__ == "__main__":
    unittest.main()
