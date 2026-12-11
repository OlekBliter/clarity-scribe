"""Логіка гри без Qt: клітинки, сусіди, закриті клітинки, хід кота (BFS).

Модуль не імпортує Qt, щоб його можна було перевіряти окремо від інтерфейсу.
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

Key = tuple[int, int]
"""Осьові координати клітинки (q, r)."""

# Шість напрямків сусідів в осьових координатах.
DIRECTIONS: tuple[Key, ...] = ((1, 0), (1, -1), (0, -1), (-1, 0), (-1, 1), (0, 1))

START: Key = (0, 0)
"""Стартова клітинка кота: площа Ринок."""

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


class Board:
    """Стан однієї партії: клітинки, закриті клітинки, позиція кота, лічильник ходів."""

    def __init__(self, cells: list[Cell], rng: random.Random | None = None) -> None:
        """Створити поле з готового списку клітинок (див. ``from_json``)."""
        self.cells: dict[Key, Cell] = {}
        self.blocked: set[Key] = set()
        self.cat: Key = START
        self.moves: int = 0
        self.finished: bool = False
        self.won: bool = False
        self._rng = rng or random.Random()

    @classmethod
    def from_json(cls, path: Path = MAP_PATH, rng: random.Random | None = None) -> Board:
        """Завантажити клітинки з lviv_map.json (поле ``cells``: [q, r, x, y])."""
        raise NotImplementedError

    def neighbors(self, key: Key) -> list[Key]:
        """Сусіди клітинки, що існують на полі (до шести)."""
        raise NotImplementedError

    def is_edge(self, key: Key) -> bool:
        """Чи крайня клітинка: має менше шести сусідів на полі."""
        raise NotImplementedError

    def is_free(self, key: Key) -> bool:
        """Чи можна закрити клітинку: існує, не закрита, і там немає кота."""
        raise NotImplementedError

    def new_game(self, blocked_count: int = 16) -> None:
        """Почати нову партію: кіт на старті, випадкові закриті клітинки.

        Закриті клітинки не потрапляють на старт і на два кільця навколо нього.
        """
        raise NotImplementedError

    def play(self, key: Key) -> Outcome:
        """Хід гравця: закрити клітинку, потім хід кота.

        Немає шляху до краю → WON; кіт ступив на крайню клітинку → ESCAPED;
        інакше → CAT_MOVED. Невалідний клік → IGNORED, поле не змінюється.
        """
        raise NotImplementedError

    def route(self) -> list[Key]:
        """Найкоротший шлях кота до краю (BFS), від поточної клітинки; [] якщо шляху немає."""
        raise NotImplementedError
