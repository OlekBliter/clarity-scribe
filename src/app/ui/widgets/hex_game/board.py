"""Логіка гри без Qt: клітинки, сусіди, закриті клітинки, хід кота (BFS).

Модуль не імпортує Qt, щоб його можна було перевіряти окремо від інтерфейсу.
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

# Шість напрямків сусідів в осьових координатах.
DIRECTIONS: tuple[Key, ...] = ((1, 0), (1, -1), (0, -1), (-1, 0), (-1, 1), (0, 1))

START: Key = (0, 0)
"""Стартова клітинка кота: площа Ринок."""

SAFE_RADIUS = 2
"""Старт і стільки кілець навколо нього ніколи не закриваються на початку партії."""

MAP_PATH = Path(__file__).with_name("lviv_map.json")


class Outcome(Enum):
    """Результат ходу гравця."""

    IGNORED = "ignored"  # клік не змінив поле (клітинка закрита, зайнята котом або гра скінчилась)
    CAT_MOVED = "cat_moved"  # кіт зробив крок, гра триває
    WON = "won"  # у кота немає шляху до краю
    ESCAPED = "escaped"  # кіт ступив на крайню клітинку


@dataclass(frozen=True)
class Cell:
    """Клітинка поля: осьові координати й центр у пікселях поля 720×520."""

    q: int
    r: int
    x: float
    y: float

    @property
    def key(self) -> Key:
        return (self.q, self.r)


def hex_distance(a: Key, b: Key) -> int:
    """Кількість кроків між двома клітинками на нескінченній гексагональній сітці."""
    dq, dr = a[0] - b[0], a[1] - b[1]
    return (abs(dq) + abs(dr) + abs(dq + dr)) // 2


class Board:
    """Стан однієї партії: клітинки, закриті клітинки, позиція кота, лічильник ходів."""

    def __init__(self, cells: list[Cell], rng: random.Random | None = None) -> None:
        """Створити поле з готового списку клітинок (див. ``from_json``).

        Поле одразу готове до гри, але без закритих клітинок: для звичайної
        партії викличте ``new_game()``.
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
        """Завантажити клітинки з lviv_map.json (поле ``cells``: [q, r, x, y])."""
        data = json.loads(Path(path).read_text("utf-8"))
        cells = [Cell(int(q), int(r), float(x), float(y)) for q, r, x, y in data["cells"]]
        return cls(cells, rng)

    def neighbors(self, key: Key) -> list[Key]:
        """Сусіди клітинки, що існують на полі (до шести)."""
        q, r = key
        return [(q + dq, r + dr) for dq, dr in DIRECTIONS if (q + dq, r + dr) in self.cells]

    def is_edge(self, key: Key) -> bool:
        """Чи крайня клітинка: має менше шести сусідів на полі."""
        return key in self.edges

    def is_free(self, key: Key) -> bool:
        """Чи можна закрити клітинку: існує, не закрита, і там немає кота."""
        return key in self.cells and key not in self.blocked and key != self.cat

    def new_game(self, blocked_count: int = 16) -> None:
        """Почати нову партію: кіт на старті, випадкові закриті клітинки.

        Закриті клітинки не потрапляють на старт і на два кільця навколо нього.
        """
        candidates = sorted(key for key in self.cells if hex_distance(key, START) > SAFE_RADIUS)
        self.blocked = set(self._rng.sample(candidates, min(blocked_count, len(candidates))))
        self.cat = START
        self.moves = 0
        self.finished = False
        self.won = False
        self._route = self._find_route()

    def play(self, key: Key) -> Outcome:
        """Хід гравця: закрити клітинку, потім хід кота.

        Немає шляху до краю → WON; кіт ступив на крайню клітинку → ESCAPED;
        інакше → CAT_MOVED. Невалідний клік → IGNORED, поле не змінюється.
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
        """Найкоротший шлях кота до краю (BFS), від поточної клітинки; [] якщо шляху немає."""
        return list(self._route)

    def _find_route(self) -> list[Key]:
        """BFS від кота до найближчої вільної крайньої клітинки, включно з обома кінцями.

        Серед однаково коротких шляхів обирається перший за порядком DIRECTIONS,
        тож кіт ходить передбачувано.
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
