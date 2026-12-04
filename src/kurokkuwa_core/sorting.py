"""Sorting helpers shared by the apps. Pure."""
import re

_DIGITS = re.compile(r"(\d+)").split  # compiled once: this runs for every entry of every sort


def natural_key(name: str) -> list:
    """Case-insensitive, digits compared as numbers: 'img2' < 'img10'."""
    parts = _DIGITS(name.casefold())
    parts[1::2] = [int(t) for t in parts[1::2]]  # split() puts the digit runs at the odd positions
    return parts
