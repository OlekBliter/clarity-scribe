"""Game logic without Qt: cells, neighbors, blocked cells, cat movement (BFS).

This module does not import Qt, so it can be tested independently of the UI.
"""
from __future__ import annotations

import json
import random
from collections import deque
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

Key = tuple[int, int]
"""Осьові координати клітинки (q, r)."""

# Six neighbor directions in axial coordinates.
DIRECTIONS: tuple[Key, ...] = ((1, 0), (1, -1), (0, -1), (-1, 0), (-1, 1), (0, 1))

START: Key = (0, 0)
"""Стартова клітинка кота: площа Ринок."""

SAFE_RADIUS = 2
"""Старт і стільки кілець навколо нього ніколи не закриваються на початку партії."""

MAP_PATH = Path(__file__).with_name("lviv_map.json")


class Outcome(Enum):
    """Result of the player's move."""

    IGNORED = "ignored"  # Click did not change the board (blocked cell, cat's cell, or game over).
    CAT_MOVED = "cat_moved"  # The cat moved; the game continues.
    WON = "won"  # The cat has no path to the edge.
    ESCAPED = "escaped"  # The cat reached an edge cell.


@dataclass(frozen=True)
class Cell:
    """Board cell: axial coordinates and center in the 720×520 board's pixel coordinates."""

    q: int
    r: int
    x: float
    y: float

    @property
    def key(self) -> Key:
        return (self.q, self.r)


def hex_distance(a: Key, b: Key) -> int:
    """Number of steps between two cells on an infinite hexagonal grid."""
    dq, dr = a[0] - b[0], a[1] - b[1]
    return (abs(dq) + abs(dr) + abs(dq + dr)) // 2


class Board:
    """State of one game: cells, blocked cells, cat position, and move counter."""

    def __init__(self, cells: list[Cell], rng: random.Random | None = None) -> None:
        """Create a board from a prepared list of cells (see ``from_json``).

        The board is ready to play but has no blocked cells. For a regular
        game, call ``new_game()``.
        """
        self.cells: dict[Key, Cell] = {cell.key: cell for cell in cells}
        if START not in self.cells:
            raise ValueError(f"стартової клітинки {START} немає серед клітинок поля")
        self.edges: frozenset[Key] = frozenset(key for key in self.cells if len(self.neighbors(key)) < 6)
        if START in self.edges:
            raise ValueError("стартова клітинка не може бути крайньою")
        self.blocked: set[Key] = set()
        self.cat: Key = START
        self.moves: int = 0
        self.finished: bool = False
        self.won: bool = False
        self._rng = rng or random.Random()
        self._route: list[Key] = self._find_route()

    @classmethod
    def from_json(cls, path: Path = MAP_PATH, rng: random.Random | None = None) -> Board:
        """Load cells from lviv_map.json (the ``cells`` field: [q, r, x, y])."""
        data = json.loads(Path(path).read_text("utf-8"))
        cells = [Cell(int(q), int(r), float(x), float(y)) for q, r, x, y in data["cells"]]
        return cls(cells, rng)

    def neighbors(self, key: Key) -> list[Key]:
        """Neighbors of a cell that exist on the board (up to six)."""
        q, r = key
        return [(q + dq, r + dr) for dq, dr in DIRECTIONS if (q + dq, r + dr) in self.cells]

    def is_edge(self, key: Key) -> bool:
        """Whether a cell is on the edge: it has fewer than six neighbors on the board."""
        return key in self.edges

    def is_free(self, key: Key) -> bool:
        """Whether a cell can be blocked: it exists, is not already blocked, and has no cat."""
        return key in self.cells and key not in self.blocked and key != self.cat

    def new_game(self, blocked_count: int = 16) -> None:
        """Start a new game: place the cat at the start and add random blocked cells.

        Blocked cells cannot be placed on the start cell or within two rings of it.
        """
        candidates = sorted(key for key in self.cells if hex_distance(key, START) > SAFE_RADIUS)
        self.blocked = set(self._rng.sample(candidates, min(blocked_count, len(candidates))))
        self.cat = START
        self.moves = 0
        self.finished = False
        self.won = False
        self._route = self._find_route()

    def play(self, key: Key) -> Outcome:
        """Player's turn: block a cell, then move the cat.

        No path to the edge → WON; cat reaches an edge cell → ESCAPED;
        otherwise → CAT_MOVED. Invalid click → IGNORED; the board is unchanged.
        """
        if self.finished or not self.is_free(key):
            return Outcome.IGNORED
        self.blocked.add(key)
        self.moves += 1

        path = self._find_route()
        if not path:
            self.finished, self.won = True, True
            self._route = []
            return Outcome.WON

        self.cat = path[1]
        if self.is_edge(self.cat):
            self.finished, self.won = True, False
            self._route = []
            return Outcome.ESCAPED
        self._route = path[1:]
        return Outcome.CAT_MOVED

    def route(self) -> list[Key]:
        """Shortest path from the cat's current cell to the edge (BFS); [] if no path exists."""
        return list(self._route)

    def _find_route(self) -> list[Key]:
        """BFS from the cat to the nearest unblocked edge cell, including both endpoints.

        When paths have the same length, choose the first in DIRECTIONS order,
        so the cat moves predictably.
        """
        came_from: dict[Key, Key | None] = {self.cat: None}
        queue = deque([self.cat])
        while queue:
            current = queue.popleft()
            if current != self.cat and self.is_edge(current):
                path = [current]
                while (previous := came_from[path[-1]]) is not None:
                    path.append(previous)
                return path[::-1]
            for neighbor in self.neighbors(current):
                if neighbor not in came_from and neighbor not in self.blocked:
                    came_from[neighbor] = current
                    queue.append(neighbor)
        return []
