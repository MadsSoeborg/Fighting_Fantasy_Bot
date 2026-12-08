from engine.utils import print_error

# Special page id meaning "the adventure ends here".
GAME_OVER = "GAME_OVER"


class BaseHandler:
    def __init__(self, game_engine):
        self.game = game_engine

    @property
    def character(self):
        return self.game.character

    def display(self, page_data):
        self.game.display_page_text(page_data)

    def goto(self, page_id):
        self.game.goto(page_id)

    def branch(self, page_data, passed):
        """Move to the page's 'success' or 'failure' outcome."""
        self.goto(page_data["outcomes"]["success" if passed else "failure"])

    def prompt_option(self, count):
        """Ask for a numbered option (global commands allowed).
        Returns the 0-based index, or None if the player quit."""
        while True:
            cmd = self.game.get_input_cmd()
            if self.game.handle_global_commands(cmd):
                if not self.game.running:
                    return None
                continue
            if cmd.isdigit() and 1 <= int(cmd) <= count:
                return int(cmd) - 1
            print_error("Invalid choice.")
