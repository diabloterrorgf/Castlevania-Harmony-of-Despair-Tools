"""Example Castle.json out of the level that build_example_castle.js made in the editor (projects/Example Castle.json).

The castle stands on a part of the game's Chapter 4 and some spikes of Chapter 1. The file only names these parts: the Level
Editor takes them from the player's own game (tools/hodlib/gamepieces.py). It then is the same level, cell for cell.
Run:  python examples/link_example_castle.py"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from hodlib import gamepieces   # noqa: E402

NAME = "Example Castle.json"
PIECES = [   # (as build_example_castle.js stamps them)
    {"stage": "stage00_05", "rect": [112, 16, 128, 73], "at": [0, 0], "layers": ["fg", "bg", "hit"]},
    {"stage": "stage00_05", "rect": [197, 28, 42, 12], "at": [85, 12], "layers": ["placements"]},     # Brauner and his chest
    {"stage": "stage00_00", "rect": [118, 144, 3, 2], "at": [82, 45], "layers": ["fg", "hit"]},       # floor spikes
]

if __name__ == "__main__":
    out = os.path.join(ROOT, "examples", NAME)
    gamepieces.write(out, gamepieces.link(gamepieces.read(os.path.join(ROOT, "projects", NAME)), pieces=PIECES))
    print("written", out)
