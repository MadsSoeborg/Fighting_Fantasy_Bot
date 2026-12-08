import contextlib
import io
import json
import os
import tempfile
import unittest
from unittest import mock

from engine.game import GameEngine
from engine.storage import SaveManager
from models.character import Character

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_data(name):
    with open(os.path.join(ROOT, "data", name), encoding="utf-8") as f:
        return json.load(f)


PAGES = load_data("pages.json")
ENEMIES = load_data("enemies.json")
ITEMS = load_data("items.json")


class MemorySaveManager(SaveManager):
    """SaveManager that keeps its JSON in memory (fast, still exercises serialization)."""

    def __init__(self):
        super().__init__(file_path=None)
        self._json = "{}"

    def _load_all(self):
        return json.loads(self._json)

    def _save_all(self, data):
        self._json = json.dumps(data)


def make_character(**overrides):
    char = Character("Tester")
    char.skill = char.max_skill = 10
    char.stamina = char.max_stamina = 20
    char.luck = char.max_luck = 10
    char.gold = 10
    for key, value in overrides.items():
        setattr(char, key, value)
    return char


class EngineTestCase(unittest.TestCase):
    """Gives each test a fresh engine with a temporary save file and silenced output."""

    in_memory_saves = False

    def setUp(self):
        if self.in_memory_saves:
            save_manager = MemorySaveManager()
        else:
            tmp = tempfile.TemporaryDirectory()
            self.addCleanup(tmp.cleanup)
            save_manager = SaveManager(os.path.join(tmp.name, "characters.json"))
        self.engine = GameEngine(PAGES, ENEMIES, ITEMS, save_manager=save_manager)
        self.engine.character = make_character()
        self.engine.running = True

        self.output = io.StringIO()
        redirect = contextlib.redirect_stdout(self.output)
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)

        clear = mock.patch("os.system")
        clear.start()
        self.addCleanup(clear.stop)

    @property
    def char(self):
        return self.engine.character

    def run_page(self, page_id, inputs=()):
        """Dispatch one page with scripted input. Fails if the page asks for more input."""
        self.char.current_location = page_id
        with mock.patch("builtins.input", side_effect=list(inputs)):
            self.engine.dispatch(PAGES[page_id])
        return self.char.current_location
