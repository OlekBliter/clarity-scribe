"""Одноразова підготовка src/app/ui/widgets/hex_game/lviv_map.json. У збірку не входить.

Дані: OpenStreetMap, © OpenStreetMap contributors, ODbL 1.0
(https://www.openstreetmap.org/copyright). Згенерований JSON — похідна база
даних OSM і поширюється під ODbL; на мапі обов'язковий підпис з ``attribution``.

Запуск з кореня репозиторію (лише стандартна бібліотека Python):
    python tools/build_lviv_map.py                      # завантажити з OSM API і зібрати
    python tools/build_lviv_map.py --cache osm_cache    # зберегти/перевикористати завантаження

Формат JSON (координати — пікселі поля 720×520):
    cells:          [[q, r, x, y], ...]  центри шестикутників (pointy-top, осьові q, r);
                    (0, 0) — площа Ринок
    district_lines: [[[x, y], ...], ...] лінії між районами
    districts:      [{"name", "x", "y"}, ...] назви районів і точки підписів
    airport:        [x, y]
    px_per_km:      пікселів поля на кілометр, для масштабу «1 км»
"""
from __future__ import annotations

import argparse
import json
import math
import time
import urllib.request
from collections import deque
from datetime import date
from pathlib import Path

FIELD_WIDTH = 720
FIELD_HEIGHT = 520
HEX_SIZE = 13.0  # крок сітки: радіус шестикутника від центру до вершини
MARGIN = 28.0  # відступ міста від країв поля
SIMPLIFY_PX = 0.6  # допуск спрощення ліній районів, пікселі
KM_PER_DEG_LAT = 111.32

OSM_API = "https://api.openstreetmap.org/api/0.6"
USER_AGENT = "clarityscribe-map-build/1.0"
CITY_RELATION = 2032280  # Львів
DISTRICT_RELATIONS = {  # райони міста
    2123677: "Галицький",
    2128327: "Залізничний",
    2126564: "Личаківський",
    2126575: "Сихівський",
    2126586: "Франківський",
    2128329: "Шевченківський",
}
AIRPORT_WAY = 644567509  # аеропорт «Львів»
RYNOK_RELATION = 2166192  # площа Ринок, стартова клітинка

OUTPUT = Path(__file__).resolve().parents[1] / "src/app/ui/widgets/hex_game/lviv_map.json"

Point = tuple[float, float]
Ring = list[Point]
Cell = tuple[int, int, float, float]

# Сусіди в осьових координатах; збігається з hex_game.board.DIRECTIONS.
DIRECTIONS = ((1, 0), (1, -1), (0, -1), (-1, 0), (-1, 1), (0, 1))


# --- Завантаження -----------------------------------------------------------

class Osm:
    """Вузли й лінії з відповідей ``/full`` OSM API."""

    def __init__(self, cache: Path | None) -> None:
        self.cache = cache
        self.nodes: dict[int, Point] = {}  # id -> (lon, lat)
        self.ways: dict[int, list[int]] = {}
        self.relations: dict[int, dict] = {}

    def load(self, kind: str, osm_id: int) -> None:
        """Завантажити об'єкт з усіма вузлами й лініями (кешується на диску)."""
        path = self.cache / f"{kind}_{osm_id}.json" if self.cache else None
        if path and path.exists():
            data = json.loads(path.read_text("utf-8"))
        else:
            url = f"{OSM_API}/{kind}/{osm_id}/full.json"
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=120) as response:
                data = json.load(response)
            time.sleep(1)  # чемно щодо OSM API
            if path:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(data), "utf-8")
        for element in data["elements"]:
            if element["type"] == "node":
                self.nodes[element["id"]] = (element["lon"], element["lat"])
            elif element["type"] == "way":
                self.ways[element["id"]] = element["nodes"]
            else:
                self.relations[element["id"]] = element

    def member_ways(self, relation_id: int, roles: tuple[str, ...] = ("outer", "inner", "")) -> list[int]:
        return [m["ref"] for m in self.relations[relation_id]["members"]
                if m["type"] == "way" and m["role"] in roles]

    def rings(self, relation_id: int) -> list[list[int]]:
        """Замкнені кільця мультиполігона (outer та inner) як списки id вузлів."""
        chains = merge_chains([self.ways[w] for w in self.member_ways(relation_id)])
        open_chains = [c for c in chains if c[0] != c[-1]]
        if open_chains:
            raise ValueError(f"relation {relation_id}: {len(open_chains)} незамкнених ліній")
        return chains

    def coords(self, node_ids: list[int]) -> list[Point]:
        return [self.nodes[n] for n in node_ids]


def merge_chains(chains: list[list[int]]) -> list[list[int]]:
    """Склеїти лінії зі спільними кінцевими вузлами в довші лінії або кільця."""
    pending = [list(c) for c in chains]
    merged: list[list[int]] = []
    while pending:
        current = pending.pop()
        changed = True
        while changed and current[0] != current[-1]:
            changed = False
            for i, other in enumerate(pending):
                if other[0] == current[-1]:
                    current += other[1:]
                elif other[-1] == current[-1]:
                    current += other[-2::-1]
                elif other[-1] == current[0]:
                    current = other + current[1:]
                elif other[0] == current[0]:
                    current = other[::-1] + current[1:]
                else:
                    continue
                pending.pop(i)
                changed = True
                break
        merged.append(current)
    return merged


# --- Геометрія ----------------------------------------------------------------

class Projection:
    """Рівнопроміжна проєкція з поправкою cos(φ), вписана в поле з відступом."""

    def __init__(self, points: list[Point]) -> None:
        lons = [p[0] for p in points]
        lats = [p[1] for p in points]
        self.kx = math.cos(math.radians((min(lats) + max(lats)) / 2))
        width = (max(lons) - min(lons)) * self.kx
        height = max(lats) - min(lats)
        self.scale = min((FIELD_WIDTH - 2 * MARGIN) / width, (FIELD_HEIGHT - 2 * MARGIN) / height)
        self.lon0, self.lat1 = min(lons), max(lats)
        self.dx = (FIELD_WIDTH - width * self.scale) / 2
        self.dy = (FIELD_HEIGHT - height * self.scale) / 2

    def __call__(self, point: Point) -> Point:
        lon, lat = point
        return (self.dx + (lon - self.lon0) * self.kx * self.scale,
                self.dy + (self.lat1 - lat) * self.scale)

    @property
    def px_per_km(self) -> float:
        return self.scale / KM_PER_DEG_LAT


def inside(point: Point, rings: list[Ring]) -> bool:
    """Точка в мультиполігоні за правилом парності (inner-кільця вирізаються)."""
    x, y = point
    result = False
    for ring in rings:
        for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
            if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
                result = not result
    return result


def ring_area_centroid(ring: Ring) -> tuple[float, Point]:
    area = cx = cy = 0.0
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        cross = x1 * y2 - x2 * y1
        area += cross
        cx += (x1 + x2) * cross
        cy += (y1 + y2) * cross
    area /= 2
    return abs(area), (cx / (6 * area), cy / (6 * area))


def simplify(points: list[Point], tolerance: float) -> list[Point]:
    """Спрощення ламаної Дугласа — Пекера."""
    if len(points) < 3:
        return points
    (x1, y1), (x2, y2) = points[0], points[-1]
    length = math.hypot(x2 - x1, y2 - y1)
    best, index = 0.0, 0
    for i, (x, y) in enumerate(points[1:-1], 1):
        if length:
            distance = abs((x2 - x1) * (y1 - y) - (x1 - x) * (y2 - y1)) / length
        else:
            distance = math.hypot(x - x1, y - y1)
        if distance > best:
            best, index = distance, i
    if best <= tolerance:
        return [points[0], points[-1]]
    return simplify(points[:index + 1], tolerance)[:-1] + simplify(points[index:], tolerance)


def rounded(point: Point) -> list[float]:
    return [round(point[0], 1), round(point[1], 1)]


# --- Сітка ----------------------------------------------------------------------

def hex_center(origin: Point, q: int, r: int) -> Point:
    """Центр pointy-top шестикутника з осьовими координатами (q, r)."""
    return (origin[0] + HEX_SIZE * math.sqrt(3) * (q + r / 2),
            origin[1] + HEX_SIZE * 1.5 * r)


def hex_centers(city: list[Ring], origin: Point) -> list[Cell]:
    """Центри шестикутників, що лежать усередині міста; (0, 0) — у точці origin."""
    row = HEX_SIZE * 1.5
    col = HEX_SIZE * math.sqrt(3)
    cells = []
    for r in range(math.floor(-origin[1] / row) - 1, math.ceil((FIELD_HEIGHT - origin[1]) / row) + 2):
        q_min = math.floor((-origin[0]) / col - r / 2) - 1
        q_max = math.ceil((FIELD_WIDTH - origin[0]) / col - r / 2) + 1
        for q in range(q_min, q_max + 1):
            x, y = hex_center(origin, q, r)
            if inside((x, y), city):
                cells.append((q, r, x, y))
    return cells


def drop_dangling(cells: list[Cell]) -> list[Cell]:
    """Прибрати клітинки з одним сусідом (повторно, поки такі є) і відірвані від старту острівці."""
    keys = {(q, r) for q, r, _, _ in cells}
    changed = True
    while changed:
        weak = {k for k in keys
                if sum((k[0] + dq, k[1] + dr) in keys for dq, dr in DIRECTIONS) <= 1}
        changed = bool(weak)
        keys -= weak
    if (0, 0) not in keys:
        raise ValueError("стартова клітинка (0, 0) не потрапила в межі міста")
    reachable, queue = {(0, 0)}, deque([(0, 0)])
    while queue:
        q, r = queue.popleft()
        for dq, dr in DIRECTIONS:
            key = (q + dq, r + dr)
            if key in keys and key not in reachable:
                reachable.add(key)
                queue.append(key)
    return [c for c in cells if (c[0], c[1]) in reachable]


# --- Збирання -------------------------------------------------------------------

def build(osm: Osm) -> dict:
    city_rings_ll = [osm.coords(r) for r in osm.rings(CITY_RELATION)]
    project = Projection([p for ring in city_rings_ll for p in ring])
    city = [[project(p) for p in ring] for ring in city_rings_ll]

    rynok_nodes = {n for w in osm.member_ways(RYNOK_RELATION) for n in osm.ways[w]}
    origin = project(_mean(osm.coords(sorted(rynok_nodes))))
    cells = drop_dangling(hex_centers(city, origin))

    # Лінії між районами: лінії OSM, що входять у межі щонайменше двох районів.
    usage: dict[int, int] = {}
    for relation_id in DISTRICT_RELATIONS:
        for way in set(osm.member_ways(relation_id)):
            usage[way] = usage.get(way, 0) + 1
    shared = merge_chains([osm.ways[w] for w, count in usage.items() if count >= 2])
    lines = [[rounded(p) for p in simplify([project(c) for c in osm.coords(chain)], SIMPLIFY_PX)]
             for chain in shared]

    districts = []
    for relation_id, name in DISTRICT_RELATIONS.items():
        rings = [[project(p) for p in osm.coords(r)] for r in osm.rings(relation_id)]
        _, label = max(ring_area_centroid(r) for r in rings)
        if not inside(label, rings):  # увігнута форма: беремо середнє клітинок району
            own = [(x, y) for _, _, x, y in cells if inside((x, y), rings)]
            label = _mean(own) if own else label
        districts.append({"name": name, "x": round(label[0], 1), "y": round(label[1], 1)})

    airport = project(_mean(osm.coords(osm.ways[AIRPORT_WAY])))

    return {
        "attribution": "© OpenStreetMap contributors",
        "license": "ODbL-1.0",
        "source": {
            "url": "https://www.openstreetmap.org",
            "city_relation": CITY_RELATION,
            "district_relations": list(DISTRICT_RELATIONS),
            "airport_way": AIRPORT_WAY,
            "start_relation": RYNOK_RELATION,
            "retrieved": date.today().isoformat(),
        },
        "field": [FIELD_WIDTH, FIELD_HEIGHT],
        "hex_size": HEX_SIZE,
        "orientation": "pointy",
        "px_per_km": round(project.px_per_km, 3),
        "cells": [[q, r, round(x, 2), round(y, 2)] for q, r, x, y in sorted(cells, key=lambda c: (c[1], c[0]))],
        "district_lines": lines,
        "districts": districts,
        "airport": rounded(airport),
    }


def _mean(points: list[Point]) -> Point:
    return (sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cache", type=Path, help="тека для збереження відповідей OSM API")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()

    osm = Osm(args.cache)
    for relation_id in (CITY_RELATION, *DISTRICT_RELATIONS, RYNOK_RELATION):
        osm.load("relation", relation_id)
    osm.load("way", AIRPORT_WAY)

    data = build(osm)
    args.output.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", "utf-8")
    print(f"{args.output}: {len(data['cells'])} клітинок, {len(data['district_lines'])} ліній районів, "
          f"{data['px_per_km']:.1f} px/км, {args.output.stat().st_size // 1024} КБ")


if __name__ == "__main__":
    main()
