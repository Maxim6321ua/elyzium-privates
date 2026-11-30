from collections import deque

PLATFORM_X = 20
PLATFORM_Z = 30
CENTER_ROAD = 7
SIDE_ROAD = 5
SHORE_MARGIN = 6
GAP = 1
PERIOD = PLATFORM_X + GAP + PLATFORM_X + SIDE_ROAD


def large_components(land: set[tuple[int, int]], minimum: int = 2000) -> list[set[tuple[int, int]]]:
    seen: set[tuple[int, int]] = set()
    found: list[set[tuple[int, int]]] = []
    for start in land:
        if start in seen:
            continue
        stack = [start]
        seen.add(start)
        cells: set[tuple[int, int]] = set()
        while stack:
            cell = stack.pop()
            cells.add(cell)
            x, z = cell
            for nxt in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)):
                if nxt in land and nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
        if len(cells) >= minimum:
            found.append(cells)
    found.sort(key=len, reverse=True)
    return found


def inland(land: set[tuple[int, int]], margin: int = SHORE_MARGIN) -> set[tuple[int, int]]:
    """Land at least `margin` steps from water. The shore ring stays untouched."""
    if margin <= 0:
        return set(land)
    edge = [
        (x, z)
        for x, z in land
        if (x + 1, z) not in land or (x - 1, z) not in land or (x, z + 1) not in land or (x, z - 1) not in land
    ]
    dist = dict.fromkeys(edge, 0)
    queue: deque[tuple[int, int]] = deque(edge)
    while queue:
        x, z = queue.popleft()
        depth = dist[(x, z)]
        if depth >= margin - 1:
            continue
        for nxt in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)):
            if nxt in land and nxt not in dist:
                dist[nxt] = depth + 1
                queue.append(nxt)
    return {cell for cell in land if cell not in dist}


def _side_road(x: int, origin_x: int) -> bool:
    return (x - origin_x) % PERIOD >= PLATFORM_X + GAP + PLATFORM_X


def _contiguous(mask: list[bool], minimum: int) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    start: int | None = None
    for index, ok in enumerate(mask):
        if ok and start is None:
            start = index
        elif not ok and start is not None:
            if index - start >= minimum:
                spans.append((start, index - 1))
            start = None
    if start is not None and len(mask) - start >= minimum:
        spans.append((start, len(mask) - 1))
    return spans


def plan_island(buildable: set[tuple[int, int]]) -> tuple[list[tuple[int, int, int, int]], set[tuple[int, int]], int, int]:
    """Platforms, road cells, and the central road's Z span.

    Along X: platform, 1-block gap, platform, then a 5-block road.
    Each strip uses the same rows, counted from the central road, so neighboring
    platforms stay on one grid. A road is kept only where its full width fits.
    """
    if not buildable:
        return [], set(), 0, 0
    min_x = min(x for x, _ in buildable)
    max_x = max(x for x, _ in buildable)
    min_z = min(z for _, z in buildable)
    max_z = max(z for _, z in buildable)
    ordered_z = sorted(z for _, z in buildable)
    center = ordered_z[len(ordered_z) // 2]
    half = CENTER_ROAD // 2
    road_z0 = center - half
    road_z1 = center + half

    platforms: list[tuple[int, int, int, int]] = []

    def fits(x0: int, z0: int) -> bool:
        if z0 <= road_z1 and z0 + PLATFORM_Z - 1 >= road_z0:
            return False
        return all(
            (x, z) in buildable
            for x in range(x0, x0 + PLATFORM_X)
            for z in range(z0, z0 + PLATFORM_Z)
        )

    def fill_strip(x0: int) -> None:
        if x0 + PLATFORM_X - 1 > max_x or _side_road(x0, min_x):
            return
        step = PLATFORM_Z + GAP
        z = road_z0 - PLATFORM_Z
        while z >= min_z:
            if fits(x0, z):
                platforms.append((x0, z, x0 + PLATFORM_X - 1, z + PLATFORM_Z - 1))
            z -= step
        z = road_z1 + 1
        while z + PLATFORM_Z - 1 <= max_z:
            if fits(x0, z):
                platforms.append((x0, z, x0 + PLATFORM_X - 1, z + PLATFORM_Z - 1))
            z += step

    period = 0
    while True:
        origin = min_x + period * PERIOD
        if origin > max_x:
            break
        fill_strip(origin)
        fill_strip(origin + PLATFORM_X + GAP)
        period += 1

    roads: set[tuple[int, int]] = set()
    xs = list(range(min_x, max_x + 1))
    center_mask = [all((x, z) in buildable for z in range(road_z0, road_z1 + 1)) for x in xs]
    for start, end in _contiguous(center_mask, PLATFORM_X):
        for x in xs[start : end + 1]:
            for z in range(road_z0, road_z1 + 1):
                roads.add((x, z))

    band_start = PLATFORM_X + GAP + PLATFORM_X
    period = 0
    while True:
        origin = min_x + period * PERIOD
        if origin > max_x:
            break
        band = [origin + band_start + offset for offset in range(SIDE_ROAD)]
        period += 1
        if band[-1] > max_x:
            continue
        zs = list(range(min_z, max_z + 1))
        side_mask = [all((x, z) in buildable for x in band) for z in zs]
        for start, end in _contiguous(side_mask, PLATFORM_Z):
            for z in zs[start : end + 1]:
                for x in band:
                    roads.add((x, z))

    return platforms, roads, road_z0, road_z1
