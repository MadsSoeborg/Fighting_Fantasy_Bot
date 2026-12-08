import json
import os
import tempfile
from models.character import Character

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_SAVE_PATH = os.path.join(PROJECT_ROOT, "saves", "characters.json")


class SaveManager:
    def __init__(self, file_path=DEFAULT_SAVE_PATH):
        self.file_path = file_path

    def _load_all(self):
        try:
            with open(self.file_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return {}
        except json.JSONDecodeError:
            return {}

    def _save_all(self, data):
        directory = os.path.dirname(self.file_path) or "."
        os.makedirs(directory, exist_ok=True)
        # Write to a temp file and swap it in, so a crash mid-write can't corrupt the save.
        fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".save-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4)
            os.replace(tmp_path, self.file_path)
        except BaseException:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            raise

    def load_character(self, user_id):
        data = self._load_all()
        if user_id in data:
            return Character.from_dict(data[user_id])
        return None

    def save_character(self, character):
        data = self._load_all()
        data[character.user_id] = character.to_dict()
        self._save_all(data)

    def delete_character(self, user_id):
        data = self._load_all()
        if user_id in data:
            del data[user_id]
            self._save_all(data)
            return True
        return False
