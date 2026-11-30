"""Розкладка мосту між островами: настил, перила, ліхтарі й опори. Без Endstone."""

from collections import Counter

CENTER_ROAD = 7
PIER_EVERY = 8

DECK_EDGE = "minecraft:stone_bricks"
DECK_CENTER = "minecraft:polished_andesite"
RAIL = "minecraft:stone_brick_wall"
POST = "minecraft:stone_bricks"
LIGHT = "minecraft:lantern"
PIER = "minecraft:stone_bricks"
AIR = "minecraft:air"
WATER = "minecraft:water"


def central_road(rects: list[tuple[int, int, int, int]]) -> tuple[int, int] | None:
    """Платформи (min_x, min_z, max_x, max_z) → Z-смуга центральної дороги."""
    gaps: Counter[tuple[int, int]] = Counter()
    for min_x, min_z, max_x, max_z in rects:
        for other_min_x, other_min_z, other_max_x, _other_max_z in rects:
            if other_min_z <= max_z:
                continue
            if other_max_x < min_x or max_x < other_min_x:
                continue
            if other_min_z - max_z - 1 != CENTER_ROAD:
                continue
            gaps[(max_z + 1, other_min_z - 1)] += 1
    if not gaps:
        return None
    return gaps.most_common(1)[0][0]


def pier_columns(xs: list[int]) -> set[int]:
    ordered = sorted(xs)
    if not ordered:
        return set()
    start = ordered[0]
    chosen = {x for x in ordered if (x - start) % PIER_EVERY == 0}
    chosen.add(ordered[-1])
    return chosen


def column_blocks(
    x: int,
    z0: int,
    z1: int,
    deck_y: int,
    sea: int,
    seabed_at,
    pier: bool,
) -> list[tuple[int, int, int, str]]:
    """Блоки одного поперечника. seabed_at(z) — верх природного дна під цим Z."""
    blocks: list[tuple[int, int, int, str]] = []
    edges = {z0, z1}
    for z in range(z0, z1 + 1):
        edge = z in edges
        for y in range(seabed_at(z) + 1, deck_y):
            if pier and edge:
                blocks.append((x, y, z, PIER))
            elif y <= sea:
                blocks.append((x, y, z, WATER))
            else:
                blocks.append((x, y, z, AIR))
        shoulder = z in (z0 + 1, z1 - 1)
        deck = DECK_EDGE if edge or shoulder else DECK_CENTER
        blocks.append((x, deck_y, z, deck))
        if edge and pier:
            blocks.append((x, deck_y + 1, z, POST))
            blocks.append((x, deck_y + 2, z, LIGHT))
        elif edge:
            blocks.append((x, deck_y + 1, z, RAIL))
            blocks.append((x, deck_y + 2, z, AIR))
        else:
            blocks.append((x, deck_y + 1, z, AIR))
            blocks.append((x, deck_y + 2, z, AIR))
        blocks.append((x, deck_y + 3, z, AIR))
    return blocks
