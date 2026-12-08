import random

from colorama import Fore, Style

STARTING_INVENTORY = ("Sword", "Leather Armour", "Backpack")
STARTING_PROVISIONS = 10
PROVISION_HEAL = 4


class Character:
    # Effect keys handled by apply_effects. The engine layers interactive
    # effects (e.g. choosing which item to hand over) on top of these.
    EFFECT_KEYS = frozenset(
        {
            "stamina",
            "skill",
            "luck",
            "gold",
            "gold_cap",
            "provisions",
            "add_items",
            "remove_items",
            "lose_random_items",
        }
    )

    def __init__(self, name, user_id="local_player"):
        self.name = name
        self.user_id = str(user_id)
        self.skill = self.roll_dice(1) + 6
        self.stamina = self.roll_dice(2) + 12
        self.luck = self.roll_dice(1) + 6
        self.max_skill = self.skill
        self.max_stamina = self.stamina
        self.max_luck = self.luck
        self.inventory = list(STARTING_INVENTORY)
        self.gold = self.roll_dice(1) + 8
        self.provisions = STARTING_PROVISIONS
        self.current_location = "1"
        # Enemy id of the most recent opponent, used by 'condition_combat' pages.
        self.last_enemy_fought = None

    @staticmethod
    def roll_dice(number_of_dice):
        return sum(random.randint(1, 6) for _ in range(number_of_dice))

    # --- Stats ---

    def take_damage(self, amount):
        self.stamina = max(0, self.stamina - amount)

    def heal(self, amount):
        self.stamina = min(self.max_stamina, self.stamina + amount)

    def is_dead(self):
        return self.stamina <= 0

    def test_skill(self):
        return self.roll_dice(2) <= self.skill

    def test_luck(self):
        """Roll 2d6 against LUCK; every test costs 1 LUCK point."""
        if self.luck <= 0:
            return False
        is_lucky = self.roll_dice(2) <= self.luck
        self.luck -= 1
        return is_lucky

    def _change_stat(self, stat, delta):
        """Change a stat, clamped to 0..initial value. Returns the amount actually applied."""
        old = getattr(self, stat)
        new = max(0, min(getattr(self, "max_" + stat), old + delta))
        setattr(self, stat, new)
        return new - old

    # --- Inventory ---

    def find_item(self, item_name):
        """Return the inventory entry matching item_name (case-insensitive), or None."""
        wanted = item_name.lower()
        return next((item for item in self.inventory if item.lower() == wanted), None)

    def has_item(self, item_name):
        return self.find_item(item_name) is not None

    def add_item(self, item_name):
        if not self.has_item(item_name):
            self.inventory.append(item_name)

    def remove_item(self, item_name):
        item = self.find_item(item_name)
        if item:
            self.inventory.remove(item)
        return item is not None

    def eat_provision(self):
        if self.provisions <= 0:
            return "You have no provisions left!"
        if self.stamina >= self.max_stamina:
            return "Your stamina is already full."

        self.provisions -= 1
        self.heal(PROVISION_HEAL)
        return (
            f"You ate a meal. Stamina is now {self.stamina}/{self.max_stamina}. "
            f"Provisions left: {self.provisions}"
        )

    # --- Effects ---

    def apply_effects(self, effects):
        """Apply a page's non-interactive effects and return a human-readable summary."""
        summary = []

        for stat in ("stamina", "skill", "luck"):
            requested = effects.get(stat, 0)
            if requested:
                applied = self._change_stat(stat, requested)
                note = "" if applied == requested else " (limited by your Initial score)"
                summary.append(f"{applied:+d} {stat.upper()}{note}")

        gold = effects.get("gold")
        if gold == "set_to_0":
            if self.gold:
                summary.append(f"Lost all Gold (-{self.gold})")
            self.gold = 0
        elif isinstance(gold, int) and gold:
            old = self.gold
            self.gold = max(0, self.gold + gold)
            summary.append(f"{self.gold - old:+d} Gold")

        if "gold_cap" in effects and self.gold > effects["gold_cap"]:
            lost = self.gold - effects["gold_cap"]
            self.gold = effects["gold_cap"]
            summary.append(f"-{lost} Gold")

        provisions = effects.get("provisions", 0)
        if provisions:
            old = self.provisions
            self.provisions = max(0, self.provisions + provisions)
            summary.append(f"{self.provisions - old:+d} Provisions")

        for item in effects.get("add_items", []):
            if not self.has_item(item):
                self.add_item(item)
                summary.append(f"Gained: {item}")

        for item in effects.get("remove_items", []):
            if self.remove_item(item):
                summary.append(f"Lost: {item}")

        lost = []
        for _ in range(effects.get("lose_random_items", 0)):
            if not self.inventory:
                break
            item = random.choice(self.inventory)
            self.inventory.remove(item)
            lost.append(item)
        if lost:
            summary.append(f"Lost random items: {', '.join(lost)}")

        return ", ".join(summary)

    # --- Persistence ---

    def to_dict(self):
        data = dict(self.__dict__)
        data["inventory"] = list(self.inventory)
        return data

    @classmethod
    def from_dict(cls, data):
        # Constructing first means fields added in newer versions get defaults
        # when loading older saves.
        char = cls(name=data["name"], user_id=data.get("user_id", "local_player"))
        char.__dict__.update(data)
        char.inventory = list(char.inventory)
        return char

    def __str__(self):
        inventory_str = ", ".join(self.inventory) if self.inventory else "Empty"
        return (
            f"{Fore.YELLOW}{Style.BRIGHT}=== {self.name}'s Stats ==={Style.RESET_ALL}\n"
            f"SKILL:   {self.skill}/{self.max_skill}\n"
            f"STAMINA: {self.stamina}/{self.max_stamina}\n"
            f"LUCK:    {self.luck}/{self.max_luck}\n"
            f"Gold: {self.gold} | Provisions: {self.provisions}\n"
            f"Inventory: {inventory_str}"
        )
