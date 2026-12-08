import ast
import functools
import operator
import os
import random
import re
import textwrap

import pyfiglet
from colorama import Fore, Style, init

# Initialize colorama
init(autoreset=True)


# --- Output ---


def clear_screen():
    os.system("cls" if os.name == "nt" else "clear")


@functools.cache
def _ascii_art(text):
    # pyfiglet re-reads its font file on every call, so cache rendered headers.
    return pyfiglet.figlet_format(text, font="small")


def print_header(text):
    print(f"{Fore.CYAN}{_ascii_art(text)}{Style.RESET_ALL}")
    print(f"{Fore.CYAN}{'=' * 60}{Style.RESET_ALL}")


def print_wrapped(text, width=70):
    text = textwrap.dedent(text).strip()
    for paragraph in text.splitlines():
        print(textwrap.fill(paragraph, width=width))
    print()


def print_bold(text):
    print(f"{Style.BRIGHT}{text}{Style.RESET_ALL}")


def print_error(text):
    print(f"{Fore.RED}{text}{Style.RESET_ALL}")


def print_success(text):
    print(f"{Fore.GREEN}{text}{Style.RESET_ALL}")


def print_warning(text):
    print(f"{Fore.YELLOW}{text}{Style.RESET_ALL}")


def print_info(text):
    print(f"{Fore.BLUE}{text}{Style.RESET_ALL}")


# --- Input ---


def pause(message="Press Enter to continue..."):
    input(f"\n{message}")


def ask_yes_no(prompt):
    return input(f"{prompt} (y/n): ").strip().lower() in ("y", "yes")


# --- Dice ---

_DICE_PATTERN = re.compile(r"^\s*(\d*)d(\d+)\s*$", re.IGNORECASE)


def roll_dice(number_of_dice=1, sides=6):
    return sum(random.randint(1, sides) for _ in range(number_of_dice))


def roll_spec(spec="1d6"):
    """Roll dice described in standard notation, e.g. '1d6' or '2d6'."""
    match = _DICE_PATTERN.match(spec)
    if not match:
        raise ValueError(f"Invalid dice notation: {spec!r}")
    count = int(match.group(1) or 1)
    return roll_dice(count, int(match.group(2)))


def dice_sides(spec="1d6"):
    """The (min, max) total a dice spec can produce."""
    match = _DICE_PATTERN.match(spec)
    if not match:
        raise ValueError(f"Invalid dice notation: {spec!r}")
    count = int(match.group(1) or 1)
    return count, count * int(match.group(2))


def match_roll(table, roll):
    """Look up a roll in a table keyed by single values ('3') or ranges ('2-6')."""
    for key, value in table.items():
        low, _, high = key.partition("-")
        if int(low) <= roll <= int(high or low):
            return value
    return None


# --- Safe arithmetic (for effect templates such as "-{roll}*3") ---

_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.FloorDiv: operator.floordiv,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def safe_arithmetic(expression):
    """Evaluate a simple integer expression without using eval()."""

    def _eval(node):
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.Constant) and type(node.value) is int:
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _OPERATORS:
            return _OPERATORS[type(node.op)](_eval(node.left), _eval(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _OPERATORS:
            return _OPERATORS[type(node.op)](_eval(node.operand))
        raise ValueError(f"Unsupported expression: {expression!r}")

    return _eval(ast.parse(expression, mode="eval"))
