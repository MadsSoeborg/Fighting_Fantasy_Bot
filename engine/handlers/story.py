from .base import BaseHandler
from engine.utils import print_success, print_wrapped, clear_screen, print_header, pause


class StoryHandler(BaseHandler):

    def handle_choice(self, page_data):
        self.display(page_data)
        choices = page_data["choices"]
        options = list(choices.keys())

        for i, text in enumerate(options, 1):
            print(f"{i}. {text}")

        idx = self.prompt_option(len(options))
        if idx is not None:
            self.goto(choices[options[idx]])

    def handle_auto(self, page_data):
        self.display(page_data)
        if page_data.get("effects"):
            summary = self.game.apply_effects(page_data["effects"])
            if summary:
                print_success(f"Update: {summary}")
        pause()
        self.goto(page_data["next"])

    def handle_game_over(self, page_data):
        clear_screen()
        print_header("GAME OVER")
        print_wrapped(page_data.get('text', ''))
        self.game.end_game()
        pause("Press Enter to return to menu...")

    def handle_victory(self, page_data):
        clear_screen()
        print_header("VICTORY!")
        print_wrapped(page_data.get('text', ''))
        print_success("You have conquered the City of Thieves!")
        self.game.end_game()
        pause("Press Enter to return to menu...")
