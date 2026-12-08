# Fighting Fantasy: City of Thieves (CLI Edition)

A text-based RPG engine that brings the classic *Fighting Fantasy* gamebook experience to your terminal. This project digitizes Steve Jackson and Ian Livingstone's **Book 5: City of Thieves**, managing all the dice rolling, inventory tracking, and combat mechanics so you can focus on surviving Port Blacksand.

## Features

*   **Interactive Fiction:** Play through the complete text adventure. Your choices determine whether you survive or perish.
*   **Automated Rules:** The engine handles all 2d6 dice rolls for Combat, *Test Your Luck*, and Skill checks instantly.
*   **RPG Mechanics:** Automatically tracks your **SKILL**, **STAMINA**, **LUCK**, Gold, and Inventory.
*   **Save System:** Your progress is auto-saved after every page (in `saves/characters.json`). You can quit at any time and resume exactly where you left off.
*   **Retro Visuals:** Features colored text output and ASCII art headers.
*   **Data-Driven:** The entire story is powered by JSON files, making it easy to mod or fix.

## Installation & Setup

You need **Python 3.11 or newer** installed on your computer.

1.  **Clone or Download** this repository.
2.  Open your terminal (Command Prompt, PowerShell, or Terminal).
3.  Navigate to the game folder:
    ```bash
    cd madssoeborg-fighting_fantasy_bot
    ```
4.  Install the required libraries (Colorama for colors, Pyfiglet for ASCII art):
    ```bash
    pip install -r requirements.txt
    ```
5.  **Run the Game:**
    ```bash
    python main.py
    ```

## How to Play

Once the game is running, you will see the Main Menu.

### Main Menu
*   **1. New Game:** Create a fresh character. (Warning: Overwrites existing save).
*   **2. Continue:** Resume your adventure from the last page visited.
*   **3. View Stats:** Check your character sheet.
*   **4. Delete:** Wipe your save file.

### In-Game Controls
When reading the story, you interact by typing commands into the terminal prompt `>`.

*   **Make a Choice:** Type the **Number** of the option you want to take (e.g., `1`, `2`).
*   **`s`** - **Show Stats:** Displays your current Health, Gold, Items, and Skills.
*   **`e`** - **Eat Provision:** Consumes 1 Provision to heal 4 STAMINA points (cannot exceed initial Stamina).
*   **`q`** - **Quit:** Saves and returns to the main menu.

### Combat & Events
*   **Combat:** Press `Enter` to fight each Attack Round. The game handles attack rolls automatically.
*   **Running away:** When a fight allows escape, type `r` instead. Fleeing costs 2 STAMINA, since the enemy strikes as you go.
*   **Multiple enemies:** When fighting several foes at once, pick a target each round by number. The others still attack you.
*   **Luck:** When you wound an enemy or are wounded, you may *Test Your Luck* (`y`). This costs 1 LUCK point. When you wound an enemy, Lucky adds +2 damage and Unlucky gives -1. When you are wounded, Lucky gives -1 damage and Unlucky +1.

## Editing the Story

For how the engine works internally, see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

All story content lives in `data/`:

*   `pages.json` holds every page, keyed by page id. The `type` field picks the handler (see `GameEngine.page_handlers` in `engine/game.py`).
*   `enemies.json` holds enemy stats, referenced by id from combat pages.
*   `items.json` holds item categories (e.g. `magic`, `silver`), used by checks such as `{"category": "silver"}`, and item powers (`attack_bonus`, `heal_after_battle`).

After editing, run the tests. `tests/test_data.py` checks for broken links, unknown page types, effects or rules, item-name typos, and dice tables that don't cover every roll:

```bash
python -m unittest discover -s tests -t .
```

## Development

Install the development tools (Ruff for linting and formatting, plus pre-commit):

```bash
pip install -r requirements-dev.txt
pre-commit install   # optional: lint and format staged files on every commit
```

Before pushing, run:

```bash
ruff check --fix .   # lint (and auto-fix what it safely can)
ruff format .        # format
python -m unittest discover -s tests -t .
```

Lint rules and formatting live in `pyproject.toml`. GitHub Actions (`.github/workflows/ci.yml`) runs all three on every pull request and on pushes to `main`. Tests run on the oldest and newest supported Python (3.11 and 3.15).

## Cheat Code
Struggling to survive?
*   When creating a new character, name yourself `Ian Livingstone` to activate **God Mode** (Max stats + 50 Gold).

## Credits
*   Based on the gamebook *City of Thieves* by Ian Livingstone.
