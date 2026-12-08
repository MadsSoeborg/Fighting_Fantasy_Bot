# Architecture

This document describes how the Fighting Fantasy CLI engine is put together: the layers, how a page is played, the data formats that drive the story, and how to extend it.

## Design in one paragraph

The application is a **data-driven state machine**. Each page of the gamebook is a JSON object in `data/pages.json`. Its `type` says *what kind* of page it is (a choice, a fight, a luck test, a shop…). The engine looks up the page the player is on, hands it to the handler registered for that type, and the handler moves the player to the next page by setting `character.current_location`. The only state is the `Character`, which is saved after every page. The story itself contains no code, and the code contains no story.

## Layers

```mermaid
flowchart TD
    main["main.py<br/>menu, data loading"] --> engine["engine/game.py<br/>GameEngine: loop, dispatch,<br/>effects, requirements"]
    engine --> handlers["engine/handlers/*<br/>one handler per page family"]
    engine --> storage["engine/storage.py<br/>SaveManager"]
    handlers --> engine
    engine --> model["models/character.py<br/>Character: stats, inventory"]
    handlers --> model
    storage --> model
    handlers --> utils["engine/utils.py<br/>output, input, dice, safe arithmetic"]
    engine --> utils
    data[("data/*.json<br/>pages, enemies, items")] -. loaded by .-> main
    saves[("saves/characters.json")] -. read/written by .-> storage
```

| Layer | Module | Responsibility | Does **not** |
|---|---|---|---|
| Entry point | `main.py` | Loads `data/*.json`, shows the main menu, exits cleanly on Ctrl+C | Know about page types |
| Engine | `engine/game.py` | Game loop, page dispatch, navigation, effects that need input or item categories, requirement checks, character creation | Implement individual page mechanics |
| Handlers | `engine/handlers/` | The rules for each page type (combat, tests, shops…) | Touch the save file directly |
| Model | `models/character.py` | The character sheet: stats, inventory, gold, provisions, and the non-interactive effects | Do any input/output except `__str__` |
| Persistence | `engine/storage.py` | Load, save and delete characters as JSON | Know about the game rules |
| Utilities | `engine/utils.py` | Coloured output, `pause`/`ask_yes_no`, dice notation, roll tables, safe arithmetic | Hold any state (beyond a header cache) |

## Directory layout

```
main.py                  Entry point and main menu
engine/
  game.py                GameEngine
  storage.py             SaveManager
  utils.py               Shared helpers
  handlers/
    base.py              BaseHandler + the GAME_OVER sentinel
    story.py             choice, auto, game_over, victory
    combat.py            combat, multi_combat
    commerce.py          transaction, shop, shop_multi, pawn_shop, dice_game
    checks.py            tests, conditions, effects, random events
models/
  character.py           Character
data/
  pages.json             The story (page id -> page)
  enemies.json           Enemy stats (enemy id -> name/skill/stamina)
  items.json             Item categories and item powers
saves/                   Save games (gitignored, created on first save)
tests/                   unittest suite (see "Testing")
```

## Runtime flow

### Startup

`main.py` loads the three data files (exiting with a clear message if one is missing or malformed), builds a single `GameEngine`, and loops on the main menu. **New Game** runs `create_character_flow()` and then `play()`. **Continue** runs `play()` on the saved character.

### The game loop (`GameEngine.play`)

```mermaid
flowchart TD
    start([play]) --> load[Load character from save]
    load --> loop{running?}
    loop -- no --> done([return to menu])
    loop -- yes --> sentinel{location ==<br/>GAME_OVER?}
    sentinel -- yes --> over[handle_game_over<br/>deletes save] --> done
    sentinel -- no --> lookup[Look up page in story_data]
    lookup --> dispatch[dispatch: call handler for page type]
    dispatch --> ended{game ended?<br/>victory / game over page}
    ended -- yes --> done
    ended -- no --> dead{STAMINA 0?}
    dead -- yes --> over
    dead -- no --> save[save_character] --> loop
```

Key points:

- **Handlers never return a value.** They communicate by calling `goto(page_id)` (which sets `character.current_location`), by calling `game.end_game()`, or by setting `game.running = False` when the player quits.
- **Saving happens once per page**, after the handler finishes, and also when the player quits. If the process is killed mid-page, the player resumes at the start of that page with their state from before it.
- **Death is checked centrally.** Any handler can reduce STAMINA to 0. The loop notices and runs the game-over flow. Combat pages also route to their `lose` outcome, which is normally the `GAME_OVER` sentinel.
- **`GAME_OVER` is a pseudo page id**, defined in `engine/handlers/base.py`, that any outcome can point to. It ends the game even when the player is still alive (e.g. swallowing the wrong pill).
- **Game over and victory both delete the save.**

### Dispatch

`GameEngine.__init__` builds `page_handlers`, a dict from page `type` to a bound handler method, once. `dispatch()` looks up the page's type (defaulting to `choice`) and calls the handler. An unknown type stops the game with an error rather than crashing. The data tests ensure this never happens with the shipped story.

## Handlers

All handlers subclass `BaseHandler`, which gives them `self.game`, `self.character`, `display()` (header + page text), `goto()`, `branch()` (move to the `success`/`failure` outcome), and `prompt_option()`. `prompt_option()` is the numbered-choice prompt that also accepts the global commands `s` (stats), `e` (eat) and `q` (save & quit).

| Handler | Page types | Notes |
|---|---|---|
| `StoryHandler` | `choice`, `auto`, `game_over`, `victory` | `auto` applies optional `effects` then continues to `next` |
| `CombatHandler` | `combat`, `multi_combat` | See [Combat](#combat) |
| `CommerceHandler` | `transaction`, `shop`, `shop_multi`, `pawn_shop`, `dice_game` | Transactions support a gold `cost` and a `requires` check per option |
| `CheckHandler` | `effect`, `random_effect`, `special_heal`, `luck_test`, `luck_test_double`, `skill_test`, `random_test`, `condition_*`, `random_encounter` | Conditions resolve instantly with no input |

### Combat

Combat follows the standard gamebook rules:

- **Attack Strength** is 2d6 + SKILL for each side. The higher one wounds the other for 2 STAMINA. A tie means no damage.
- **Luck in combat** is optional. When you wound an enemy, Lucky gives +2 damage and Unlucky −1. When you are wounded, Lucky gives −1 damage and Unlucky +1. Each test costs 1 LUCK.
- **`combat`** fights the listed enemies one at a time.
- **`multi_combat`** fights them simultaneously. Each round you choose one target. Every other enemy still attacks: if its Attack Strength beats yours it wounds you, otherwise you parry it.

Per-page `rules` (all optional) modify a fight:

| Rule | Effect |
|---|---|
| `player_attack_modifier` | Added to your Attack Strength (e.g. −2 when fighting bare-handed) |
| `enemy_extra_damage` | Extra damage each time an enemy wounds you |
| `enemy_extra_damage_on_roll` | `{"roll", "threshold", "damage"}`: each round, roll; on ≤ threshold you lose `damage` |
| `escape_unconditional` | Page id; you may type `r` to flee at any time, taking a 2-point wound |
| `escape_after_rounds` | `{"rounds", "page"}`: the fight ends and you leave after that many rounds |
| `escape_after` | `{"enemy", "page"}`: after killing that enemy you may flee |
| `max_rounds` | Win within N rounds → outcome `win_fast`, otherwise `win_slow` |

Item powers from `data/items.json` also apply: `attack_bonus` items add to your Attack Strength, and `heal_after_battle` items restore STAMINA after a won fight.

The last enemy fought is recorded by **id** in `character.last_enemy_fought` (and saved), so `condition_combat` pages can branch on it.

## Effects pipeline

Effects are dicts attached to pages (`effects`, `effect_template`, or a transaction option's `effect`). They are applied in two stages:

1. **`GameEngine.apply_effects`** handles effects that need the engine:
   - `give_items`: the player chooses N items from a category or an explicit list to hand over
   - `lose_category`: all items in a category are lost
   - `lose_gold_or_item`: a pickpocket takes either your purse or a random item
2. **`Character.apply_effects`** handles the rest: `stamina`, `skill`, `luck` (clamped to 0 and the Initial score), `gold` (an int or `"set_to_0"`), `gold_cap`, `provisions`, `add_items`, `remove_items` and `lose_random_items`.

Both stages return a human-readable summary that the handler prints. The set of supported keys is exposed as `GameEngine.EFFECT_KEYS`, and the data tests reject any page that uses a key outside it.

`random_effect` pages contain templates such as `"stamina": "-{roll}*3"`. The roll is substituted and the result is evaluated with `safe_arithmetic`, which parses the expression with `ast` and only allows integer `+ - * //`. It never calls `eval`.

## Requirements

One function, `GameEngine.meets_requirement(check)`, answers "does the player have X?" for every condition page and for transaction `requires`. A check is exactly one of:

| Check | Meaning |
|---|---|
| `{"item": "Lantern"}` | Carries that item (case-insensitive) |
| `{"category": "magic", "count": 2}` | Carries at least `count` (default 1) items of a category in `items.json` |
| `{"gold": 10}` | Has at least that much gold |
| `{"provisions": 2}` | Has at least that many provisions |

## Data formats

### `pages.json`

A dict of page id → page. Ids are strings: book section numbers (`"248"`), plus sub-pages the original book handles in prose (`"248_pay_items"`). The header shows only the number before the underscore. The start page is `"1"`.

| `type` | Required fields | Moves to |
|---|---|---|
| `choice` (default) | `text`, `choices` {label: page} | the chosen page |
| `auto` | `text`, `next`, optional `effects` | `next` |
| `effect` | `effects`, `next` | `next` |
| `random_effect` | `effect_template`, `next`, optional `dice_roll` | `next` |
| `special_heal` | `heal_per_arrow`, `next`, optional `effects` | `next` |
| `transaction` | `choices` {label: {`next`, `cost`?, `requires`?, `effect`?}} | the chosen option's `next` |
| `shop` / `shop_multi` | `items` {name: price}, `next` | `next` |
| `pawn_shop` | `items` {name: value}, `next` | `next` |
| `dice_game` | `rules`, `next` | `next` |
| `luck_test` | `outcomes` {`lucky`, `unlucky`} | an outcome |
| `luck_test_double` | `outcomes` {`lucky_lucky`, `lucky_unlucky`, `unlucky_lucky`, `unlucky_unlucky`} | an outcome |
| `skill_test` | `outcomes` {`success`, `failure`} | an outcome |
| `random_test` | `outcomes` {roll or range such as `"2-6"`: page}, optional `dice_roll` | an outcome |
| `condition_item` | `check`, `outcomes` {`success`, `failure`} | an outcome |
| `condition_item_any` / `condition_multi` | `checks` (any / all must pass), `outcomes` | an outcome |
| `condition_gold` | `check` {`amount`}, `outcomes` | an outcome |
| `condition_combat` | `check` {`last_enemy_fought`: enemy id}, `outcomes` | an outcome |
| `combat` / `multi_combat` | `enemies` [ids], `outcomes` {`win`, `lose`} (or `win_fast`/`win_slow`), optional `rules` | an outcome or an escape page |
| `random_encounter` | `encounters` {roll: enemy id}, `outcomes` | like `combat` |
| `game_over` / `victory` | `text` | ends the game |

### `enemies.json`

Enemy id → `{"name", "skill", "stamina"}`. Combat works on copies, so the table is never mutated.

### `items.json`

- `categories`: name → list of item names, used by `category` checks, `give_items` and `lose_category`
- `attack_bonus`: item → Attack Strength bonus while carried
- `heal_after_battle`: item → STAMINA restored after a won fight

### Save file

`saves/characters.json` maps a user id (always `"local_player"` in the CLI; the field is a leftover from the project's Discord-bot origins) to `Character.to_dict()`. Writes go to a temp file that is then swapped in with `os.replace`, so a crash can't leave a half-written save. `Character.from_dict` constructs a fresh character first and then overlays the saved fields, so saves from older versions load with defaults for any newly added fields.

## Testing

Run from the repository root:

```bash
python -m unittest discover -s tests -t .
```

| File | What it covers |
|---|---|
| `tests/test_data.py` | **Story validation.** Every page type has a handler, every link resolves, every enemy exists, every effect/rule/requirement is supported, roll tables cover every result, and every referenced item can actually be obtained (catching typos like `Black Pearls` vs `Six Black Pearls`). Run it after every story edit. |
| `tests/test_character.py` | `Character` stats and effects, `SaveManager` round trips and corruption handling, dice and safe-arithmetic utilities |
| `tests/test_engine.py` | Handler behaviour with scripted input and patched dice, the game loop (quit, death, game over), and a fuzz test that plays 150 games with random input to catch crashes in any page |

`tests/helpers.py` provides `EngineTestCase` (a fresh engine with a temporary or in-memory save, silenced output, and a `run_page(page_id, inputs)` helper) and `make_character()`.

## Extending

**Add a page using existing mechanics:** edit `data/pages.json` and run the tests.

**Add a new page type:**
1. Write a `handle_<type>(self, page_data)` method on the most fitting handler (or a new `BaseHandler` subclass registered in `GameEngine.handlers`). It must end by calling `goto()`, `end_game()`, or returning after the player quits.
2. Register it in `GameEngine.page_handlers`.
3. Teach `tests/test_data.py` about its links (`page_links`) and required outcomes, and add a handler test.

**Add a new effect:** non-interactive effects go in `Character.apply_effects` and `Character.EFFECT_KEYS`. Effects that need input or item categories go in `GameEngine.apply_effects` and `ENGINE_EFFECT_KEYS`.

**Add a combat rule:** implement it in `CombatHandler`, document it in the class docstring, and add the key to `COMBAT_RULES` in `tests/test_data.py`.

## Known limitations

- Input and output go straight to `input()`/`print()`, so the engine is terminal-only. A different front end, such as the original Discord bot, would need an I/O abstraction passed into the handlers.
- One save slot (`"local_player"`).
- Some items' special powers described in the story (e.g. `Healing Herbs (1d6)`, `Golden Brooch (Lucky)`) are not modelled yet. `items.json` is the place to add them.
- `Shield` and `Bunch of Flowers` are checked by the story but never handed out. They are listed in `KNOWN_UNOBTAINABLE` in `tests/test_data.py`.
