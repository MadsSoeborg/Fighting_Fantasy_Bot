import json
import os
import sys
from engine.game import GameEngine
from engine.utils import clear_screen, print_header, print_error, pause

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


def load_json(filename):
    path = os.path.join(DATA_DIR, filename)
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError as e:
        print_error(f"FATAL: Could not load data file. {e}")
    except json.JSONDecodeError as e:
        print_error(f"FATAL: JSON format error in {filename}. {e}")
    sys.exit(1)


def main_menu():
    engine = GameEngine(
        story_data=load_json("pages.json"),
        enemy_data=load_json("enemies.json"),
        item_data=load_json("items.json"),
    )

    while True:
        clear_screen()
        print_header("FIGHTING FANTASY: CITY OF THIEVES")
        print("1. New Game / Create Character")
        print("2. Continue Adventure")
        print("3. View Character Stats")
        print("4. Delete Character")
        print("5. Quit")

        choice = input("\nSelect an option: ").strip()

        if choice == "1":
            if engine.create_character_flow():
                engine.play()
        elif choice == "2":
            engine.play()
        elif choice == "3":
            clear_screen()
            engine.show_stats()
        elif choice == "4":
            confirm = input("Are you sure you want to delete your character? (y/n): ")
            if confirm.strip().lower() == 'y':
                if engine.delete_character():
                    print("Character deleted.")
                else:
                    print("No character to delete.")
                pause()
        elif choice == "5":
            print("Goodbye!")
            return


if __name__ == "__main__":
    os.system('')  # Enables ANSI colour codes in older Windows consoles.
    try:
        main_menu()
    except (KeyboardInterrupt, EOFError):
        # Progress is saved after every page, so it is safe to exit here.
        print("\nGoodbye!")
