"""Одноразова підготовка src/app/ui/widgets/hex_game/lviv_map.json. У збірку не входить.

Джерело меж міста й районів: OpenStreetMap (ODbL), © OpenStreetMap contributors.

JSON:
    cells:     [[q, r, x, y], ...]  центри шестикутників у пікселях поля 720×520
    districts: лінії між районами
    labels:    назви районів з позиціями
    airport:   позиція аеропорту
"""
from __future__ import annotations

from pathlib import Path

FIELD_WIDTH = 720
FIELD_HEIGHT = 520
HEX_STEP = 13.0
OUTPUT = Path(__file__).resolve().parents[1] / "src/app/ui/widgets/hex_game/lviv_map.json"


def load_boundaries() -> tuple[object, list[object]]:
    """Межа міста й межі районів з вивантаження OpenStreetMap."""
    raise NotImplementedError


def project(lon: float, lat: float) -> tuple[float, float]:
    """Географічні координати → пікселі поля 720×520."""
    raise NotImplementedError


def hex_centers(city: object) -> list[tuple[int, int, float, float]]:
    """Центри шестикутників усередині міста; старт (0, 0) — площа Ринок."""
    raise NotImplementedError


def drop_dangling(cells: list[tuple[int, int, float, float]]) -> list[tuple[int, int, float, float]]:
    """Прибрати клітинки, що мають лише одного сусіда."""
    raise NotImplementedError


def main() -> None:
    """Зібрати й записати lviv_map.json."""
    raise NotImplementedError


if __name__ == "__main__":
    main()
