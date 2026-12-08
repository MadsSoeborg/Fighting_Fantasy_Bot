import random

from colorama import Fore, Style

from models.character import Character
from engine.storage import SaveManager
from engine.utils import (
    clear_screen, print_header, print_error, print_success, print_warning,
    print_wrapped, print_bold, pause,
)
from engine.handlers import CombatHandler, StoryHandler, CommerceHandler, CheckHandler
from engine.handlers.base import GAME_OVER

GOD_MODE_NAME = "ian livingstone"


class GameEngine:
    # Effects that need the engine (player choices, item categories) rather
    # than just the character sheet.
    ENGINE_EFFECT_KEYS = frozenset({"give_items", "lose_category", "lose_gold_or_item"})
    EFFECT_KEYS = Character.EFFECT_KEYS | ENGINE_EFFECT_KEYS

    def __init__(self, story_data, enemy_data, item_data=None, save_manager=None, user_id="local_player"):
        self.story_data = story_data
        self.enemy_data = enemy_data
        self.item_data = item_data or {}
        self.item_categories = self.item_data.get("categories", {})
        self.user_id = user_id
        self.character = None
        self.running = False
        self.game_ended = False

        self.save_manager = save_manager or SaveManager()

        story = StoryHandler(self)
        combat = CombatHandler(self)
        commerce = CommerceHandler(self)
        check = CheckHandler(self)
        self.handlers = {'story': story, 'combat': combat, 'commerce': commerce, 'check': check}

        self.page_handlers = {
            # Story
            "choice":             story.handle_choice,
            "auto":               story.handle_auto,
            "game_over":          story.handle_game_over,
            "victory":            story.handle_victory,
            # Combat
            "combat":             combat.handle_combat,
            "multi_combat":       combat.handle_multi_combat,
            # Commerce
            "transaction":        commerce.handle_transaction,
            "shop":               commerce.handle_shop,
            "shop_multi":         commerce.handle_shop,
            "pawn_shop":          commerce.handle_pawn_shop,
            "dice_game":          commerce.handle_dice_game,
            # Checks / conditions
            "luck_test":          check.handle_luck_test,
            "luck_test_double":   check.handle_luck_test_double,
            "skill_test":         check.handle_skill_test,
            "random_test":        check.handle_random_test,
            "effect":             check.handle_effect,
            "random_effect":      check.handle_random_effect,
            "condition_item":     check.handle_condition_item,
            "condition_multi":    check.handle_condition_multi,
            "condition_item_any": check.handle_condition_item_any,
            "condition_gold":     check.handle_condition_gold,
            "condition_combat":   check.handle_condition_combat,
            "random_encounter":   check.handle_random_encounter,
            "special_heal":       check.handle_special_heal,
        }

    # --- Persistence Wrappers ---
    def save_character(self):
        if self.character:
            self.save_manager.save_character(self.character)

    def load_character(self):
        return self.save_manager.load_character(self.user_id)

    def delete_character(self):
        return self.save_manager.delete_character(self.user_id)

    # --- Navigation ---
    def goto(self, page_id):
        self.character.current_location = str(page_id)

    def end_game(self):
        """Finish the adventure (death or victory): the save is wiped."""
        self.delete_character()
        self.game_ended = True
        self.running = False

    # --- Global Input ---
    def get_input_cmd(self):
        print(f"\n{Fore.LIGHTBLACK_EX}[Commands: # to choose, 's' for stats, 'e' to eat, 'q' to save & quit]{Style.RESET_ALL}")
        return input("> ").strip().lower()

    def handle_global_commands(self, cmd):
        """Handle commands available on every choice prompt. Returns True if cmd was one."""
        if cmd == 'q':
            self.running = False
            return True
        if cmd == 's':
            print(self.character)
            return True
        if cmd == 'e':
            print_bold(self.character.eat_provision())
            return True
        return False

    def display_page_text(self, page_data):
        # Sub-pages such as "248_pay_items" are labelled with their book section number.
        print_header(f"Page {self.character.current_location.split('_')[0]}")
        if page_data.get("text"):
            print_wrapped(page_data['text'])
            print("-" * 60)

    # --- Items & Requirements ---
    def items_in_category(self, category):
        """Inventory entries belonging to an item category from data/items.json."""
        members = {name.lower() for name in self.item_categories[category]}
        return [item for item in self.character.inventory if item.lower() in members]

    def owned_items(self, names):
        """Inventory entries matching any of the given item names."""
        found = (self.character.find_item(name) for name in names)
        return [item for item in found if item]

    def _item_bonus(self, table):
        """Sum the values of the items in an items.json table that the player carries."""
        return sum(value for item, value in self.item_data.get(table, {}).items()
                   if self.character.has_item(item))

    def attack_bonus(self):
        return self._item_bonus("attack_bonus")

    def heal_after_battle(self):
        return self._item_bonus("heal_after_battle")

    def meets_requirement(self, check):
        """Evaluate a requirement such as {"item": X}, {"category": C, "count": N},
        {"gold": N} or {"provisions": N}."""
        c = self.character
        if "item" in check:
            return c.has_item(check["item"])
        if "category" in check:
            return len(self.items_in_category(check["category"])) >= check.get("count", 1)
        if "gold" in check:
            return c.gold >= check["gold"]
        if "provisions" in check:
            return c.provisions >= check["provisions"]
        raise ValueError(f"Unknown requirement: {check}")

    @staticmethod
    def describe_requirement(check):
        if "item" in check:
            return check["item"]
        if "category" in check:
            count = check.get("count", 1)
            return f"{count} {check['category']} item{'s' if count > 1 else ''}"
        if "gold" in check:
            return f"{check['gold']} Gold"
        if "provisions" in check:
            return f"{check['provisions']} Provisions"
        return str(check)

    def choose_items(self, candidates, count, prompt):
        """Let the player pick `count` items from candidates (all of them if there aren't more)."""
        candidates = list(candidates)
        if len(candidates) <= count:
            return candidates
        chosen = []
        while len(chosen) < count:
            print_bold(f"\n{prompt} ({len(chosen) + 1} of {count})")
            for i, item in enumerate(candidates, 1):
                print(f"{i}. {item}")
            choice = input("> ").strip()
            if choice.isdigit() and 1 <= int(choice) <= len(candidates):
                chosen.append(candidates.pop(int(choice) - 1))
            else:
                print_error("Invalid choice.")
        return chosen

    # --- Effects ---
    def apply_effects(self, effects):
        """Apply a page's effects, including the interactive ones, and return a summary."""
        c = self.character
        summary = []

        give = effects.get("give_items")
        if give:
            if "category" in give:
                pool = self.items_in_category(give["category"])
            else:
                pool = self.owned_items(give["items"])
            for item in self.choose_items(pool, give.get("count", 1), "Which item will you hand over?"):
                c.remove_item(item)
                summary.append(f"Gave away: {item}")

        if "lose_category" in effects:
            for item in self.items_in_category(effects["lose_category"]):
                c.remove_item(item)
                summary.append(f"Lost: {item}")

        if effects.get("lose_gold_or_item"):
            summary.append(self._pickpocket())

        rest = {k: v for k, v in effects.items() if k not in self.ENGINE_EFFECT_KEYS}
        stat_summary = c.apply_effects(rest)
        if stat_summary:
            summary.append(stat_summary)
        return ", ".join(summary)

    def _pickpocket(self):
        """A thief takes either your purse or one random item."""
        c = self.character
        targets = (["gold"] if c.gold > 0 else []) + (["item"] if c.inventory else [])
        if not targets:
            return "Nothing was stolen"
        if random.choice(targets) == "gold":
            stolen, c.gold = c.gold, 0
            return f"Your purse was stolen (-{stolen} Gold)"
        item = random.choice(c.inventory)
        c.remove_item(item)
        return f"Stolen: {item}"

    # --- The Dispatcher ---
    def dispatch(self, page_data):
        ptype = page_data.get("type", "choice")
        handler = self.page_handlers.get(ptype)
        if handler:
            handler(page_data)
        else:
            print_error(f"Unknown Page Type: {ptype}")
            self.running = False
            pause()

    # --- Main Loop ---
    def play(self):
        self.character = self.load_character()
        if not self.character:
            print_error("No character found. Create one first!")
            pause()
            return

        self.running = True
        self.game_ended = False
        while self.running:
            clear_screen()
            page_id = self.character.current_location

            if page_id == GAME_OVER:
                self.handlers['story'].handle_game_over({"text": "Your adventure ends here."})
                break

            page_data = self.story_data.get(page_id)
            if not page_data:
                print_error(f"FATAL: Page {page_id} missing.")
                pause()
                break

            self.dispatch(page_data)

            if self.game_ended:
                break
            if self.character.is_dead():
                print_error("\nYour STAMINA has reached 0.")
                pause()
                self.handlers['story'].handle_game_over({"text": "You have died."})
                break

            # Saved after every page, and also when the player quits.
            self.save_character()

    def show_stats(self):
        character = self.load_character()
        if character:
            print(character)
        else:
            print_error("No character found. Create one first!")
        pause()

    def create_character_flow(self):
        clear_screen()
        print_header("NEW ADVENTURE")
        if self.load_character():
            print_warning("Character exists. Overwrite? (y/n)")
            if input("> ").strip().lower() != 'y':
                return False

        name = input("\nName: ").strip() or "Adventurer"
        self.character = Character(name=name, user_id=self.user_id)

        if name.lower() == GOD_MODE_NAME:
            print_success("GOD MODE")
            c = self.character
            c.skill = c.max_skill = 12
            c.stamina = c.max_stamina = 24
            c.luck = c.max_luck = 12
            c.gold = 50

        self.save_character()
        print(self.character)
        pause()
        return True
