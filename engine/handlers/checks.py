from engine.utils import (
    match_roll,
    pause,
    print_bold,
    print_error,
    print_info,
    print_success,
    print_warning,
    roll_spec,
    safe_arithmetic,
)

from .base import BaseHandler


def evaluate_template(value, roll):
    """Turn an effect template such as "-{roll}*3" into a number."""
    if isinstance(value, str) and "{roll}" in value:
        return safe_arithmetic(value.format(roll=roll))
    return value


class CheckHandler(BaseHandler):
    # --- Effects ---

    def handle_effect(self, page_data):
        self.display(page_data)
        if page_data.get("effects"):
            summary = self.game.apply_effects(page_data["effects"])
            if summary:
                print_success(f"Update: {summary}")
        pause()
        self.goto(page_data["next"])

    def handle_random_effect(self, page_data):
        self.display(page_data)
        pause("Press Enter to roll...")
        roll = roll_spec(page_data.get("dice_roll", "1d6"))
        print_info(f"You rolled a {roll}!")

        effects = {
            key: evaluate_template(val, roll) for key, val in page_data["effect_template"].items()
        }
        summary = self.game.apply_effects(effects)
        if summary:
            print_success(f"Result: {summary}")
        pause()
        self.goto(page_data["next"])

    def handle_special_heal(self, page_data):
        self.display(page_data)
        heal_unit = page_data.get("heal_per_arrow", 2)
        print_info("The old man looks at your wounds...")
        while True:
            answer = input("How many arrows hit you? (0 if none): ").strip()
            if answer.isdigit():
                arrows = int(answer)
                break

        if arrows > 0:
            before = self.character.stamina
            self.character.heal(arrows * heal_unit)
            print_success(f"Regained {self.character.stamina - before} STAMINA.")

        if page_data.get("effects"):
            summary = self.game.apply_effects(page_data["effects"])
            if summary:
                print_warning(f"Exchange: {summary}")

        pause()
        self.goto(page_data["next"])

    # --- Tests ---

    def handle_luck_test(self, page_data):
        self.display(page_data)
        print_info(f"Your Luck: {self.character.luck}")
        pause("Press Enter to Test Your Luck...")

        if self.character.test_luck():
            print_success("LUCKY! ✨")
            self.goto(page_data["outcomes"]["lucky"])
        else:
            print_error("UNLUCKY! 💀")
            self.goto(page_data["outcomes"]["unlucky"])
        pause()

    def handle_luck_test_double(self, page_data):
        self.display(page_data)
        results = []
        for label in ("First", "Second"):
            print_bold(f"\n--- {label} Test (Luck: {self.character.luck}) ---")
            pause("Press Enter to Test Your Luck...")
            lucky = self.character.test_luck()
            (print_success if lucky else print_error)("LUCKY!" if lucky else "UNLUCKY!")
            results.append("lucky" if lucky else "unlucky")

        self.goto(page_data["outcomes"]["_".join(results)])
        pause()

    def handle_skill_test(self, page_data):
        self.display(page_data)
        print_info(f"Your Skill: {self.character.skill}")
        pause("Press Enter to Test Your Skill...")

        if self.character.test_skill():
            print_success("SUCCESS!")
            self.goto(page_data["outcomes"]["success"])
        else:
            print_error("FAILURE!")
            self.goto(page_data["outcomes"]["failure"])
        pause()

    def handle_random_test(self, page_data):
        self.display(page_data)
        pause("Press Enter to roll...")
        roll = roll_spec(page_data.get("dice_roll", "1d6"))
        print_info(f"You rolled a {roll}.")

        target = match_roll(page_data["outcomes"], roll)
        if target is None:
            print_error(f"No outcome defined for a roll of {roll}.")
            self.game.running = False
        else:
            self.goto(target)
        pause()

    # --- Conditions (resolved automatically, no input needed) ---

    def handle_condition_item(self, page_data):
        self.branch(page_data, self.game.meets_requirement(page_data["check"]))

    def handle_condition_item_any(self, page_data):
        self.branch(page_data, any(self.game.meets_requirement(c) for c in page_data["checks"]))

    def handle_condition_multi(self, page_data):
        # Checks are written as {"type": "item", "value": "Lotus Flower"}.
        checks = [{c["type"]: c["value"]} for c in page_data["checks"]]
        self.branch(page_data, all(self.game.meets_requirement(c) for c in checks))

    def handle_condition_gold(self, page_data):
        self.branch(page_data, self.game.meets_requirement({"gold": page_data["check"]["amount"]}))

    def handle_condition_combat(self, page_data):
        """Branch on which enemy (by id in data/enemies.json) we fought most recently."""
        target = page_data["check"]["last_enemy_fought"]
        self.branch(page_data, self.character.last_enemy_fought == target)

    # --- Encounters ---

    def handle_random_encounter(self, page_data):
        self.display(page_data)
        pause("Press Enter to see what appears...")
        roll = roll_spec(page_data.get("dice_roll", "1d6"))
        enemy_id = match_roll(page_data["encounters"], roll)
        print_warning(
            f"You rolled a {roll}. A creature appears! "
            f"It is a {self.game.enemy_data[enemy_id]['name']}!"
        )

        combat_data = {"enemies": [enemy_id], "outcomes": page_data["outcomes"]}
        self.game.handlers["combat"].handle_combat(combat_data, show_page=False)
