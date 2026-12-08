from colorama import Fore, Style

from engine.utils import (
    ask_yes_no,
    pause,
    print_bold,
    print_error,
    print_info,
    print_success,
    print_warning,
    roll_dice,
    roll_spec,
)

from .base import BaseHandler

WOUND_DAMAGE = 2  # Standard damage of a successful hit.
ESCAPE_DAMAGE = 2  # Fleeing gives the enemy a free hit.


class CombatHandler(BaseHandler):
    """Combat following the standard gamebook rules.

    Supported page "rules":
      player_attack_modifier   int added to your Attack Strength (e.g. fighting bare-handed)
      enemy_extra_damage       extra STAMINA lost each time an enemy wounds you
      enemy_extra_damage_on_roll {"roll": "1d6", "threshold": N, "damage": D}: every round,
                               roll; on a result <= threshold you lose D STAMINA (e.g. fire breath)
      escape_unconditional     page id: you may run away at any time (costs a wound)
      escape_after_rounds      {"rounds": N, "page": id}: the fight ends after N rounds
      escape_after             {"enemy": id, "page": id}: once that enemy is dead you may flee
      max_rounds               win within N rounds -> outcome "win_fast", else "win_slow"

    Items listed under "attack_bonus" / "heal_after_battle" in data/items.json
    add to your Attack Strength / restore STAMINA after a won fight.
    """

    # --- Entry points ---

    def handle_combat(self, page_data, show_page=True):
        """Fight the listed enemies one at a time."""
        if show_page:
            self.display(page_data)
        enemies = self._load_enemies(page_data)
        rules = page_data.get("rules", {})
        self._announce(rules, "⚔️  COMBAT BEGINS  ⚔️")
        if len(enemies) > 1:
            print_info("Fight them one at a time.")

        forced_end = rules.get("escape_after_rounds")
        escape_after = rules.get("escape_after")
        rounds = 0

        for index, enemy in enumerate(enemies):
            self.character.last_enemy_fought = enemy["id"]
            print_bold(
                f"\nEnemy: {enemy['name']} (SKILL: {enemy['skill']}, STAMINA: {enemy['stamina']})"
            )

            while enemy["stamina"] > 0 and not self.character.is_dead():
                if forced_end and rounds >= forced_end["rounds"]:
                    print_info("\nYou manage to escape!")
                    self.goto(forced_end["page"])
                    pause()
                    return
                if self._choose_target([enemy], rules) is None:
                    self._escape(rules["escape_unconditional"])
                    return
                rounds += 1
                self._fight_round(rounds, [enemy], enemy, rules)

            if self.character.is_dead():
                break
            print_success(f"You have defeated the {enemy['name']}!")

            can_flee = (
                escape_after and escape_after["enemy"] == enemy["id"] and index + 1 < len(enemies)
            )
            if can_flee and ask_yes_no("Do you want to flee now instead of fighting on?"):
                self.goto(escape_after["page"])
                pause()
                return

        self._finish(page_data, rules, rounds)

    def handle_multi_combat(self, page_data, show_page=True):
        """Simultaneous combat: every enemy attacks each round, but you can only wound one."""
        if show_page:
            self.display(page_data)
        enemies = self._load_enemies(page_data)
        rules = page_data.get("rules", {})
        self._announce(rules, "⚔️  SIMULTANEOUS COMBAT!  ⚔️")
        print_info("You must defend against all enemies, but you can only hurt one per round.")

        rounds = 0
        while not self.character.is_dead() and any(e["stamina"] > 0 for e in enemies):
            active = [e for e in enemies if e["stamina"] > 0]
            target = self._choose_target(active, rules)
            if target is None:
                self._escape(rules["escape_unconditional"])
                return
            self.character.last_enemy_fought = target["id"]
            rounds += 1
            self._fight_round(rounds, active, target, rules)
            if target["stamina"] <= 0:
                print_success(f"You have defeated the {target['name']}!")

        self._finish(page_data, rules, rounds)

    # --- Round mechanics ---

    def _fight_round(self, round_no, opponents, target, rules):
        print_bold(f"\n--- Round {round_no} ---")
        self._apply_hazard(rules)
        if self.character.is_dead():
            return

        modifier = rules.get("player_attack_modifier", 0) + self.game.attack_bonus()
        p_roll = roll_dice(2)
        p_attack = p_roll + self.character.skill + modifier
        mod_str = f" {modifier:+d}" if modifier else ""
        print(
            f"You rolled {p_roll} + {self.character.skill} SKILL{mod_str} = "
            f"{Fore.CYAN}{p_attack}{Style.RESET_ALL}"
        )

        for enemy in opponents:
            self._exchange(enemy, p_attack, rules, can_wound=enemy is target)
            if self.character.is_dead():
                break

        print(f"Your STAMINA: {self.character.stamina}")

    def _exchange(self, enemy, p_attack, rules, can_wound):
        """Compare Attack Strengths with one enemy and apply the wound."""
        e_roll = roll_dice(2)
        e_attack = e_roll + enemy["skill"]
        print(
            f"{enemy['name']} rolled {e_roll} + {enemy['skill']} SKILL = "
            f"{Fore.RED}{e_attack}{Style.RESET_ALL}"
        )

        if p_attack > e_attack and can_wound:
            damage = self._luck_when_wounding(WOUND_DAMAGE)
            enemy["stamina"] = max(0, enemy["stamina"] - damage)
            print_success(
                f"--> You wound the {enemy['name']} for {damage}! (Its STAMINA: {enemy['stamina']})"
            )
        elif e_attack > p_attack:
            damage = self._luck_when_wounded(WOUND_DAMAGE + rules.get("enemy_extra_damage", 0))
            self.character.take_damage(damage)
            print_error(f"<-- The {enemy['name']} wounds you for {damage}!")
        elif can_wound:
            print_info("-- Your blows clash. No damage.")
        else:
            print_info(f"-- You parry the {enemy['name']}'s attack.")

    def _apply_hazard(self, rules):
        hazard = rules.get("enemy_extra_damage_on_roll")
        if not hazard:
            return
        roll = roll_spec(hazard.get("roll", "1d6"))
        if roll <= hazard["threshold"]:
            self.character.take_damage(hazard["damage"])
            print_error(f"Special attack (rolled {roll}): you lose {hazard['damage']} STAMINA!")
        else:
            print_info(f"Special attack (rolled {roll}): it misses you.")

    # --- Luck ---

    def _luck_when_wounding(self, damage):
        if self.character.luck > 0 and ask_yes_no("Test your Luck to cause a severe wound?"):
            if self.character.test_luck():
                print_success("LUCKY! A severe wound (+2 damage).")
                return damage + 2
            print_error("UNLUCKY! It was only a graze (-1 damage).")
            return max(1, damage - 1)
        return damage

    def _luck_when_wounded(self, damage):
        if self.character.luck > 0 and ask_yes_no("Test your Luck to soften the blow?"):
            if self.character.test_luck():
                print_success("LUCKY! You minimise the blow (-1 damage).")
                return max(1, damage - 1)
            print_error("UNLUCKY! A serious blow (+1 damage).")
            return damage + 1
        return damage

    # --- Helpers ---

    def _load_enemies(self, page_data):
        # Copies, so the master enemy table is never mutated; "id" is kept for condition checks.
        return [dict(self.game.enemy_data[eid], id=eid) for eid in page_data.get("enemies", [])]

    def _announce(self, rules, banner):
        print_warning(banner)
        if "escape_unconditional" in rules:
            print_info("You may run away at any time, but the enemy will strike you as you flee.")

    def _choose_target(self, active, rules):
        """Wait for the player to start the round. Returns the enemy to attack, or None to flee."""
        can_flee = "escape_unconditional" in rules
        if len(active) == 1:
            prompt = "[Enter] attack | [r] run away > " if can_flee else "[Enter] attack > "
            answer = input(f"\n{prompt}").strip().lower()
            return None if can_flee and answer == "r" else active[0]

        print("\nChoose your target:")
        for i, e in enumerate(active, 1):
            print(f"{i}. {e['name']} (SKILL: {e['skill']}, STAMINA: {e['stamina']})")
        if can_flee:
            print("r. Run away")
        while True:
            answer = input("> ").strip().lower()
            if can_flee and answer == "r":
                return None
            if answer.isdigit() and 1 <= int(answer) <= len(active):
                return active[int(answer) - 1]
            print_error("Invalid choice.")

    def _escape(self, page):
        print_warning("\nYou turn and flee! Your opponent strikes at you as you go.")
        damage = self._luck_when_wounded(ESCAPE_DAMAGE)
        self.character.take_damage(damage)
        print_error(f"You lose {damage} STAMINA. Your STAMINA: {self.character.stamina}")
        self.goto(page)
        pause()

    def _finish(self, page_data, rules, rounds):
        outcomes = page_data["outcomes"]
        if self.character.is_dead():
            self.goto(outcomes["lose"])
        elif "max_rounds" in rules:
            if rounds <= rules["max_rounds"]:
                print_success("\nYou won the fight quickly!")
                self.goto(outcomes["win_fast"])
            else:
                print_warning("\nYou won, but the fight took too long...")
                self.goto(outcomes["win_slow"])
        else:
            print_success("\nVictory! All your foes are defeated.")
            self.goto(outcomes["win"])

        if not self.character.is_dead():
            self._heal_after_battle()
        pause()

    def _heal_after_battle(self):
        amount = self.game.heal_after_battle()
        before = self.character.stamina
        self.character.heal(amount)
        if self.character.stamina > before:
            print_success(f"Your magic items restore {self.character.stamina - before} STAMINA.")
