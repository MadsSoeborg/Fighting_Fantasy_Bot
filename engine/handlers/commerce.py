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
)

from .base import BaseHandler


class CommerceHandler(BaseHandler):
    def handle_transaction(self, page_data):
        """A choice page where options may cost gold ("cost") or need something ("requires")."""
        self.display(page_data)
        options = list(page_data["choices"].items())

        for i, (text, data) in enumerate(options, 1):
            tags = []
            if data.get("cost", 0) > 0:
                tags.append(f"{data['cost']} Gold")
            if "requires" in data:
                tags.append(f"needs {self.game.describe_requirement(data['requires'])}")
            tag_str = f" {Fore.YELLOW}({', '.join(tags)}){Style.RESET_ALL}" if tags else ""
            print(f"{i}. {text}{tag_str}")

        while True:
            idx = self.prompt_option(len(options))
            if idx is None:
                return
            _, data = options[idx]
            cost = data.get("cost", 0)

            if self.character.gold < cost:
                print_warning(f"Not enough gold! You have {self.character.gold}.")
                continue
            requirement = data.get("requires")
            if requirement and not self.game.meets_requirement(requirement):
                print_warning(f"You don't have {self.game.describe_requirement(requirement)}.")
                continue

            if cost > 0:
                self.character.gold -= cost
                print_info(f"You pay {cost} Gold.")
            if data.get("effect"):
                summary = self.game.apply_effects(data["effect"])
                if summary:
                    print_success(f"Update: {summary}")
                pause()

            self.goto(data["next"])
            return

    def handle_shop(self, page_data):
        """Buy any number of the listed items, then leave."""
        self.display(page_data)
        items = list(page_data["items"].items())  # "Item Name": cost

        while True:
            print_bold(f"\nYour Gold: {self.character.gold}")
            for i, (name, cost) in enumerate(items, 1):
                owned = " (owned)" if self.character.has_item(name) else ""
                print(f"{i}. {name} - {Fore.YELLOW}{cost} Gold{Style.RESET_ALL}{owned}")
            print(f"{len(items) + 1}. Leave Shop")

            choice = input("\nBuy which item? > ").strip()
            if choice == str(len(items) + 1):
                break
            if not (choice.isdigit() and 1 <= int(choice) <= len(items)):
                print_error("Invalid choice.")
                continue

            name, cost = items[int(choice) - 1]
            if self.character.has_item(name):
                print_warning(f"You already have the {name}.")
            elif self.character.gold < cost:
                print_warning("Not enough gold!")
            else:
                self.character.gold -= cost
                self.character.add_item(name)
                print_success(f"Bought {name}!")

        self.goto(page_data["next"])

    def handle_pawn_shop(self, page_data):
        self.display(page_data)
        prices = page_data["items"]  # "Item Name": value

        while True:
            inventory = ", ".join(self.character.inventory) or "Empty"
            print_bold(f"\nYour Inventory: {inventory}")
            print_bold(f"Your Gold: {self.character.gold}")

            sellable = self.game.owned_items(prices)
            if not sellable:
                print_warning("You have nothing else to sell here.")
                pause("Press Enter to leave...")
                break

            for i, item in enumerate(sellable, 1):
                print(
                    f"{i}. Sell {item} for "
                    f"{Fore.YELLOW}{self._price(prices, item)} Gold{Style.RESET_ALL}"
                )
            print(f"{len(sellable) + 1}. Leave")

            choice = input("\nSell what? > ").strip()
            if choice == str(len(sellable) + 1):
                break
            if not (choice.isdigit() and 1 <= int(choice) <= len(sellable)):
                print_error("Invalid choice.")
                continue

            item = sellable[int(choice) - 1]
            value = self._price(prices, item)
            self.character.remove_item(item)
            self.character.gold += value
            print_success(f"Sold {item} for {value} Gold.")

        self.goto(page_data["next"])

    @staticmethod
    def _price(prices, item):
        return next(v for k, v in prices.items() if k.lower() == item.lower())

    # --- Gambling ---

    def handle_dice_game(self, page_data):
        self.display(page_data)
        rules = page_data.get("rules", {})
        game_type = rules.get("game_type", "high_roll")

        if game_type == "high_roll":
            self._play_high_roll(rules)
        elif game_type == "hot_potato":
            self._play_hot_potato(rules)
        else:
            print_error(f"Unknown dice game: {game_type}")

        print_bold(f"\nYour Gold: {self.character.gold}")
        pause()
        self.goto(page_data["next"])

    def _play_high_roll(self, rules):
        """Everyone stakes the same amount; the single highest 2d6 roll takes the pot."""
        stake = rules.get("stake", 2)
        opponents = rules.get("opponents", 1)
        max_plays = rules.get("max_plays", 4)
        pot = stake * (opponents + 1)

        for play in range(1, max_plays + 1):
            if self.character.gold < stake:
                print_warning("You can't afford the stake.")
                break
            print_info(
                f"\nRound {play}/{max_plays} - Gold: {self.character.gold}. "
                f"Stake: {stake}, pot: {pot}"
            )
            if not ask_yes_no("Play a round?"):
                break

            my_roll = roll_dice(2)
            their_rolls = [roll_dice(2) for _ in range(opponents)]
            print(f"You rolled: {my_roll} | Opponents rolled: {', '.join(map(str, their_rolls))}")
            best_other = max(their_rolls)
            if my_roll > best_other:
                print_success(f"You win the pot of {pot} Gold!")
                self.character.gold += pot - stake
            elif my_roll < best_other:
                print_error(f"You lose your stake of {stake} Gold.")
                self.character.gold -= stake
            else:
                print("A tie for the highest roll - stakes are returned.")

    def _play_hot_potato(self, rules):
        """Take turns rolling one die; whoever rolls a 1 pays the other."""
        wager = rules.get("wager", 5)
        while True:
            pause("Press Enter to roll...")
            roll = roll_dice(1)
            print(f"You rolled: {roll}")
            if roll == 1:
                lost = min(wager, self.character.gold)
                print_error(f"You rolled a 1! You lose and pay {lost} Gold.")
                self.character.gold -= lost
                return

            opp_roll = roll_dice(1)
            print(f"Opponent rolled: {opp_roll}")
            if opp_roll == 1:
                print_success(f"Opponent rolled a 1! You win {wager} Gold.")
                self.character.gold += wager
                return
