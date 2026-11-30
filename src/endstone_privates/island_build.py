from pathlib import Path

from endstone import Player
from endstone.level import Dimension

from endstone_world_border.water import is_water, plan_column, sea_level, short_name, surface_water

from .bridge_layout import central_road, column_blocks, pier_columns
from .island_layout import SHORE_MARGIN, inland, large_components, plan_island
from .i18n import T, tr  # noqa: F401

# East of the strait between the islands (the gap is around X 448–464).
SCAN_MIN_X = 400
SCAN_MAX_X = 1450
SCAN_MIN_Z = -800
SCAN_MAX_Z = 750

FLOOR_BLOCK = "minecraft:gray_concrete"
ROAD_BLOCK = "minecraft:stone_bricks"
GRASS_BLOCK = "minecraft:grass_block"
DIRT_BLOCK = "minecraft:dirt"
AIR_BLOCK = "minecraft:air"

SCAN_BATCH = 600
PLACE_BATCH = 40

_GROUND = {
    "grass_block",
    "dirt",
    "coarse_dirt",
    "rooted_dirt",
    "podzol",
    "mycelium",
    "mud",
    "clay",
    "sand",
    "red_sand",
    "gravel",
    "stone",
    "sandstone",
    "moss_block",
    "andesite",
    "diorite",
    "granite",
    "tuff",
    "deepslate",
    "gray_concrete",
    "stone_bricks",
}
_WATER = {"water", "flowing_water"}
_AIR = {"air", "cave_air", "void_air"}
_SOIL = {"dirt", "grass_block", "coarse_dirt", "rooted_dirt", "podzol", "farmland", "dirt_path", "grass_path"}
_PAVED = {"gray_concrete", "stone_bricks"}
_BRIDGE = {"stone_bricks", "polished_andesite", "stone_brick_wall", "lantern"}
_FILL = {"dirt", "grass_block", "coarse_dirt", "rooted_dirt", "podzol", "stone_bricks", "gray_concrete", "dirt_path", "grass_path"}


def _name(block_type: str) -> str:
    return block_type.rsplit(":", 1)[-1]


def _is(block_type: str, names: set[str]) -> bool:
    return _name(block_type) in names


def _surface_at(dimension: Dimension, x: int, z: int) -> int | None:
    start = dimension.get_highest_block_y_at(x, z)

    def kind_at(y: int) -> str:
        return short_name(dimension.get_block_at(x, y, z).type)

    return surface_water(start, kind_at)


def _flatten_at(builder, dimension: Dimension, x: int, z: int, sea: int) -> None:
    cache: dict[int, str] = {}

    def kind_at(y: int) -> str:
        if y not in cache:
            cache[y] = short_name(dimension.get_block_at(x, y, z).type)
        return cache[y]

    top = surface_water(dimension.get_highest_block_y_at(x, z), kind_at)
    for y, action in plan_column(top, sea, kind_at):
        block = dimension.get_block_at(x, y, z)
        if action == "air":
            if is_water(block.type):
                block.set_type(AIR_BLOCK, False)
        else:
            builder._set_source(block)


class IslandBuilder:
    """Paves the eastern island: platforms in the ground, roads, and a bridge west."""

    def __init__(self, plugin) -> None:
        self.plugin = plugin
        self._player: Player | None = None
        self._phase = ""
        self._x = SCAN_MIN_X
        self._z = SCAN_MIN_Z
        self._land: dict[tuple[int, int], int] = {}
        self._columns: list[tuple[int, int, str]] = []
        self._index = 0
        self._platforms: list[tuple[int, int, int, int]] = []
        self._floor_y = 0
        self._dimension: Dimension | None = None
        self._scanned = 0
        self._level: dict | None = None

    def start_level_water(self) -> None:
        marker = Path(self.plugin.data_folder) / "water_level.json"
        self._level_marker = marker
        if marker.is_file() or self._level is not None:
            return
        self.plugin.server.scheduler.run_task(self.plugin, self._level_boot, delay=240)

    @property
    def running(self) -> bool:
        return self._phase != ""

    def start(self, player: Player) -> None:
        if self.running:
            self._tell(player, tr(player, 'ely.privates.island_build.start.2'))
            return
        dimension = self._overworld()
        if dimension is None:
            self._tell(player, tr(player, 'ely.privates.island_build.start.3'))
            return
        self._player = player
        self._dimension = dimension
        self._phase = "scan"
        self._x = SCAN_MIN_X
        self._z = SCAN_MIN_Z
        self._land = {}
        self._columns = []
        self._index = 0
        self._platforms = []
        self._scanned = 0
        self.plugin.logger.info("Шукаю берег східного острова.")
        self._tell(player, tr(player, 'ely.privates.island_build.start.1'))
        self.plugin.server.scheduler.run_task(self.plugin, self._tick, delay=1)

    def _overworld(self) -> Dimension | None:
        for dimension in self.plugin.server.level.dimensions:
            if dimension.type == Dimension.Type.OVERWORLD:
                return dimension
        return None

    def _tell(self, player: Player | None, text: str) -> None:
        if player is None:
            return
        try:
            player.send_message(self.plugin.messages.for_(player, "prefix") + text)
        except Exception:
            self._player = None

    def _tick(self) -> None:
        if self._phase == "scan":
            self._scan()
        elif self._phase == "place":
            self._place()
        elif self._phase == "register":
            self._register()
        elif self._phase == "repair":
            self._repair_tick()
        elif self._phase == "bridge":
            self._bridge_tick()

    def _scan(self) -> None:
        dimension = self._dimension
        if dimension is None:
            self._fail("Немає виміру.")
            return
        done = 0
        while done < SCAN_BATCH and self._z <= SCAN_MAX_Z:
            try:
                surface = self._surface(dimension, self._x, self._z)
            except Exception:
                self.plugin.logger.exception(f"Не вдалося прочитати стовп {self._x} {self._z}")
                self._fail("Сканування перервалось.")
                return
            if surface is not None:
                self._land[(self._x, self._z)] = surface
            self._x += 1
            if self._x > SCAN_MAX_X:
                self._x = SCAN_MIN_X
                self._z += 1
            done += 1
            self._scanned += 1
        if self._scanned // 100000 != (self._scanned - done) // 100000:
            self.plugin.logger.info(f"Сканування берега: {self._scanned} стовпів, суша {len(self._land)}")
        if self._z <= SCAN_MAX_Z:
            self.plugin.server.scheduler.run_task(self.plugin, self._tick, delay=1)
            return
        self._plan()

    def _surface(self, dimension: Dimension, x: int, z: int) -> int | None:
        y = dimension.get_highest_block_y_at(x, z)
        if y < 40:
            return None
        for _ in range(48):
            block = dimension.get_block_at(x, y, z)
            kind = _name(block.type)
            if kind in _WATER:
                return None
            above = dimension.get_block_at(x, y + 1, z).type if y < 319 else AIR_BLOCK
            if _is(above, _WATER):
                return None
            if kind in _GROUND:
                if kind == "stone_bricks" and self._spans_water(dimension, x, y, z):
                    return None
                return y
            if kind in _AIR:
                return None
            y -= 1
            if y < 40:
                return None
        return None

    def _plan(self) -> None:
        parts = large_components(set(self._land))
        if not parts:
            self._fail("Східний острів не знайшовся.")
            return
        platforms: list[tuple[int, int, int, int]] = []
        pave: dict[tuple[int, int], str] = {}
        island: set[tuple[int, int]] = set()
        for part in parts:
            buildable = inland(part, SHORE_MARGIN)
            if len(buildable) < 1000:
                continue
            part_platforms, roads, _road_z0, _road_z1 = plan_island(buildable)
            platforms.extend(part_platforms)
            for cell in roads:
                pave[cell] = ROAD_BLOCK
            island.update(part)
        if not platforms:
            self._fail("На острові не вмістилась жодна ціла платформа.")
            return
        for min_x, min_z, max_x, max_z in platforms:
            for x in range(min_x, max_x + 1):
                for z in range(min_z, max_z + 1):
                    pave[(x, z)] = FLOOR_BLOCK
        heights = sorted(self._land[cell] for cell in island if cell in self._land)
        floor_y = heights[len(heights) // 2]
        columns = [(x, z, block_id) for (x, z), block_id in pave.items()]
        # Стара цегляна обводка і злиплі платформи повертаються в траву.
        for cell in island:
            if cell not in pave:
                columns.append((cell[0], cell[1], ""))
        self._columns = columns
        self._platforms = platforms
        self._floor_y = floor_y
        self._index = 0
        self._phase = "place"
        self._land = {}
        self.plugin.logger.info(
            f"Острів: підлога Y {floor_y}, платформ {len(platforms)}, стовпів {len(columns)}"
        )
        self._tell(
            self._player,
            tr(self._player, 'ely.privates.island_build.plan.1', floor_y, len(platforms)),
        )
        self.plugin.server.scheduler.run_task(self.plugin, self._tick, delay=1)

    def _spans_water(self, dimension: Dimension, x: int, y: int, z: int) -> bool:
        """Настил мосту над водою. Дорога острова стоїть на землі, її це не чіпає."""
        bricks = 0
        for dy in range(1, 12):
            kind = _name(dimension.get_block_at(x, y - dy, z).type)
            if kind in _WATER:
                return True
            if kind == "stone_bricks":
                bricks += 1
                continue
            if kind in _AIR or kind in _BRIDGE:
                continue
            break
        if bricks < 2:
            return False
        for nz in (z - 4, z + 4):
            for dy in range(0, 6):
                if _name(dimension.get_block_at(x, y - dy, nz).type) in _WATER:
                    return True
        return False

    def build_bridge(self, player: Player) -> None:
        if self.running:
            self._tell(player, tr(player, 'ely.privates.island_build.build_bridge.2'))
            return
        dimension = self._overworld()
        east = [p for p in self.plugin.storage.platforms.values() if p.is_free and p.min_x >= SCAN_MIN_X]
        if dimension is None or not east:
            self._tell(player, tr(player, 'ely.privates.island_build.build_bridge.3'))
            return
        rects = [(p.min_x, p.min_z, p.max_x, p.max_z) for p in east]
        road = central_road(rects)
        if road is None:
            self._tell(player, tr(player, 'ely.privates.island_build.build_bridge.4'))
            return
        z0, z1 = road
        near = [p for p in east if p.max_z >= z0 - 2 and p.min_z <= z1 + 2]
        start_x = min(p.min_x for p in (near or east))
        self._player = player
        self._dimension = dimension
        self._bridge_job = {
            "phase": "seek",
            "z0": z0,
            "z1": z1,
            "floor": east[0].floor_y,
            "x": start_x,
            "limit": start_x - 500,
            "span": [],
            "spans": [],
            "open": [],
            "island_run": 0,
            "found": False,
            "seas": [],
            "probe": 0,
            "seabeds": {},
            "blocks": [],
            "index": 0,
        }
        self._phase = "bridge"
        self.plugin.logger.info(f"Шукаю протоку для мосту, дорога Z {z0}..{z1}, старт X {start_x}.")
        self._tell(player, tr(player, 'ely.privates.island_build.build_bridge.1'))
        self.plugin.server.scheduler.run_task(self.plugin, self._tick, delay=1)

    def _bridge_tick(self) -> None:
        job = getattr(self, "_bridge_job", None)
        if not job:
            self._phase = ""
            return
        if job["phase"] == "seek":
            self._bridge_seek()
        elif job["phase"] == "probe":
            self._bridge_probe()
        else:
            self._bridge_place()

    def _bridge_seek(self) -> None:
        dimension = self._dimension
        job = self._bridge_job
        if dimension is None:
            self._fail("Немає виміру.")
            return
        z0, z1, floor = job["z0"], job["z1"], job["floor"]
        try:
            for _ in range(24):
                if job["x"] < job["limit"] or job.get("found"):
                    break
                kind = self._span_kind(dimension, job["x"], z0, z1, floor)
                if kind == "span" or (kind == "unknown" and job["open"]):
                    job["open"].append(job["x"])
                    job["island_run"] = 0
                    sample = self._sea_sample(dimension, job["x"], z0 - 1, floor)
                    if sample is None:
                        sample = self._sea_sample(dimension, job["x"], z1 + 1, floor)
                    if sample is not None:
                        job["seas"].append(sample)
                else:
                    if job["open"]:
                        job["spans"].append(list(job["open"]))
                        job["open"] = []
                    if kind == "island":
                        job["island_run"] = job.get("island_run", 0) + 1
                        if job["spans"] and job["island_run"] >= 30:
                            job["found"] = True
                            break
                    else:
                        job["island_run"] = 0
                job["x"] -= 1
        except Exception:
            self.plugin.logger.exception("Не вдалося знайти протоку")
            self._fail("Пошук протоки перервався.")
            return
        if job["x"] >= job["limit"] and not job.get("found"):
            self.plugin.server.scheduler.run_task(self.plugin, self._tick, delay=1)
            return
        if job["open"]:
            job["spans"].append(list(job["open"]))
            job["open"] = []
        chosen = job["spans"][-1] if job["spans"] else []
        span = sorted(chosen)
        if len(span) > 80:
            span = span[-80:]
        if len(span) < 4:
            self._fail("Протоку між островами не знайшов. Міст має лягти на воду на захід від східного острова.")
            return
        job["span"] = span
        job["sea"] = max(set(job["seas"]), key=job["seas"].count) if job["seas"] else floor - 1
        job["phase"] = "probe"
        job["probe"] = 0
        self.plugin.logger.info(f"Протока X {span[0]}..{span[-1]}, море Y {job['sea']}.")
        self._tell(self._player, tr(self._player, 'ely.privates.island_build.bridge_seek.1', span[0], span[-1]))
        self.plugin.server.scheduler.run_task(self.plugin, self._tick, delay=1)

    def _span_kind(self, dimension: Dimension, x: int, z0: int, z1: int, floor: int) -> str:
        width = z1 - z0 + 1
        brick = water = land = 0
        for z in range(z0, z1 + 1):
            kind = _name(dimension.get_block_at(x, floor, z).type)
            if kind == "stone_bricks" or kind == "polished_andesite":
                brick += 1
            elif kind in _WATER or kind in _AIR:
                water += 1
            elif kind in _GROUND or kind == "gray_concrete":
                land += 1
        side_land = 0
        for z in (z0 - 1, z1 + 1):
            if self._solid_land(dimension, x, floor, z):
                side_land += 1
        if side_land == 2:
            return "island"
        if land >= max(2, width // 2):
            return "island"
        if water >= max(3, width // 2) or (brick >= width - 2 and side_land == 0):
            return "span"
        return "unknown"

    def _solid_land(self, dimension: Dimension, x: int, floor: int, z: int) -> bool:
        kind = _name(dimension.get_block_at(x, floor, z).type)
        if kind in _WATER or kind in _AIR or kind in _BRIDGE:
            return False
        return kind in _GROUND or kind == "gray_concrete"

    def _sea_sample(self, dimension: Dimension, x: int, z: int, floor: int) -> int | None:
        for y in range(floor + 2, floor - 24, -1):
            if _name(dimension.get_block_at(x, y, z).type) in _WATER:
                return y
        return None

    def _seabed(self, dimension: Dimension, x: int, z: int, floor: int, sea: int) -> int:
        """Верх природного дна. Насип прибирається, повітря під дном не заливається."""
        limit = sea - 12
        y = floor - 1
        while y >= limit:
            kind = _name(dimension.get_block_at(x, y, z).type)
            if kind in _WATER or kind in _BRIDGE:
                y -= 1
                continue
            if kind in _AIR:
                if y <= sea:
                    return y
                y -= 1
                continue
            if kind in _FILL:
                below = _name(dimension.get_block_at(x, y - 1, z).type)
                if below in _AIR:
                    return y
                y -= 1
                continue
            return y
        return y

    def _bridge_probe(self) -> None:
        dimension = self._dimension
        job = self._bridge_job
        if dimension is None:
            self._fail("Немає виміру.")
            return
        span = job["span"]
        z0, z1 = job["z0"], job["z1"]
        floor, sea = job["floor"], job["sea"]
        piers = pier_columns(span)
        end = min(job["probe"] + 6, len(span))
        try:
            while job["probe"] < end:
                x = span[job["probe"]]
                beds = {z: self._seabed(dimension, x, z, floor, sea) for z in range(z0, z1 + 1)}
                job["blocks"].extend(
                    column_blocks(x, z0, z1, floor, sea, beds.get, x in piers)
                )
                job["probe"] += 1
        except Exception:
            self.plugin.logger.exception("Не вдалося розрахувати міст")
            self._fail("Розрахунок мосту перервався.")
            return
        if job["probe"] < len(span):
            self.plugin.server.scheduler.run_task(self.plugin, self._tick, delay=1)
            return
        job["blocks"].sort(key=lambda item: (item[1], item[0], item[2]))
        job["phase"] = "place"
        job["index"] = 0
        self.plugin.logger.info(f"Міст: {len(span)} поперечників, {len(job['blocks'])} блоків.")
        self.plugin.server.scheduler.run_task(self.plugin, self._tick, delay=1)

    def _bridge_place(self) -> None:
        dimension = self._dimension
        job = self._bridge_job
        if dimension is None:
            self._fail("Немає виміру.")
            return
        blocks = job["blocks"]
        end = min(job["index"] + 36, len(blocks))
        try:
            while job["index"] < end:
                x, y, z, block_id = blocks[job["index"]]
                block = dimension.get_block_at(x, y, z)
                if block_id == "minecraft:water":
                    self._set_source(block)
                elif _name(block.type) != _name(block_id):
                    block.set_type(block_id, False)
                job["index"] += 1
        except Exception:
            self.plugin.logger.exception(f"Не вдалося поставити блок мосту {job['index']}/{len(blocks)}")
            self._fail("Ставити міст не вийшло.")
            return
        if job["index"] < len(blocks):
            self.plugin.server.scheduler.run_task(self.plugin, self._tick, delay=1)
            return
        floor = job["floor"]
        for x in job["span"]:
            self._settle_water(dimension, x, job["z0"], floor - 12, floor + 2)
        length = len(job["span"])
        self.plugin.logger.info(f"Міст готовий, довжина {length}.")
        self._tell(self._player, tr(self._player, 'ely.privates.island_build.bridge_place.1', length))
        self._phase = ""
        self._bridge_job = None

    def _place(self) -> None:
        dimension = self._dimension
        if dimension is None:
            self._fail("Немає виміру.")
            return
        total = len(self._columns)
        started = self._index
        try:
            for _ in range(PLACE_BATCH):
                if self._index >= total:
                    break
                x, z, block_id = self._columns[self._index]
                if block_id:
                    self._pave(dimension, x, z, block_id)
                else:
                    self._restore(dimension, x, z)
                self._index += 1
        except Exception:
            self.plugin.logger.exception(f"Не вдалося поставити блок {self._index}/{total}")
            self._fail("Ставити блоки не вийшло.")
            return
        if self._index // 2000 != started // 2000:
            self.plugin.logger.info(f"Острів: {self._index}/{total} стовпів")
        if self._index < total:
            self.plugin.server.scheduler.run_task(self.plugin, self._tick, delay=1)
            return
        self._phase = "register"
        self.plugin.server.scheduler.run_task(self.plugin, self._tick, delay=1)

    def _pave(self, dimension: Dimension, x: int, z: int, block_id: str) -> None:
        floor_y = self._floor_y
        surface = self._surface(dimension, x, z)
        top = max(surface if surface is not None else floor_y, floor_y)
        empty = 0
        for y in range(floor_y + 1, top + 24):
            block = dimension.get_block_at(x, y, z)
            if _is(block.type, _AIR):
                empty += 1
                if y > top and empty >= 8:
                    break
                continue
            empty = 0
            block.set_type(AIR_BLOCK, False)
        if surface is not None and surface < floor_y:
            for y in range(surface + 1, floor_y):
                block = dimension.get_block_at(x, y, z)
                if _is(block.type, _AIR) or _is(block.type, _WATER):
                    block.set_type(DIRT_BLOCK, False)
        dimension.get_block_at(x, floor_y, z).set_type(block_id, False)
        self._settle_water(dimension, x, z, floor_y - 12, floor_y + 6)

    def _settle_water(self, dimension: Dimension, x: int, z: int, y0: int, y1: int) -> None:
        """Сусідня вода лишається повним блоком, а не сходинкою після заміни."""
        for nx, nz in ((x, z), (x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)):
            for y in range(y0, y1 + 1):
                block = dimension.get_block_at(nx, y, nz)
                if is_water(block.type):
                    self._set_source(block)

    def _set_source(self, block) -> None:
        try:
            states = block.data.block_states
            if short_name(block.type) == "water" and states.get("liquid_depth", 0) == 0:
                return
        except Exception:
            pass
        try:
            data = self.plugin.server.create_block_data("minecraft:water", {"liquid_depth": 0})
            block.set_data(data, False)
        except Exception:
            try:
                block.set_type("minecraft:water", False)
            except Exception:
                return

    def _level_boot(self) -> None:
        if self._level is not None or self._level_marker.is_file():
            return
        if self.running:
            self.plugin.server.scheduler.run_task(self.plugin, self._level_boot, delay=40)
            return
        east = [p for p in self.plugin.storage.platforms.values() if p.is_free and p.min_x >= SCAN_MIN_X]
        dimension = self._overworld()
        if dimension is None:
            self._level_waits = getattr(self, "_level_waits", 0) + 1
            if self._level_waits < 15:
                self.plugin.server.scheduler.run_task(self.plugin, self._level_boot, delay=40)
            return
        if not east:
            return
        margin = 24
        min_x = min(p.min_x for p in east) - margin
        max_x = max(p.max_x for p in east) + margin
        min_z = min(p.min_z for p in east) - margin
        max_z = max(p.max_z for p in east) + margin
        columns = [(x, z) for x in range(min_x, max_x + 1) for z in range(min_z, max_z + 1)]
        self._level = {
            "phase": "sample",
            "columns": columns,
            "index": 0,
            "samples": [],
            "wet": [],
            "sea": None,
            "errors": 0,
            "dimension": dimension,
        }
        self.plugin.logger.info(f"Вирівнюю воду біля східного острова: {len(columns)} стовпів.")
        self.plugin.server.scheduler.run_task(self.plugin, self._level_tick, delay=1)

    def _level_tick(self) -> None:
        job = self._level
        if job is None:
            return
        if self.running:
            self.plugin.server.scheduler.run_task(self.plugin, self._level_tick, delay=40)
            return
        dimension = job["dimension"]
        columns = job["columns"]
        total = len(columns)
        batch = 120 if job["phase"] == "sample" else 24
        end = min(job["index"] + batch, total)
        index = job["index"]
        try:
            while index < end:
                x, z = columns[index]
                if job["phase"] == "sample":
                    top = _surface_at(dimension, x, z)
                    if top is not None:
                        job["samples"].append(top)
                        job["wet"].append((x, z))
                else:
                    _flatten_at(self, dimension, x, z, job["sea"])
                index += 1
        except Exception:
            job["errors"] += 1
            self.plugin.logger.exception(f"Не вдалося вирівняти воду острова {index}/{total}")
            index += 1
            if job["errors"] >= 8:
                self._level = None
                self.plugin.logger.error("Вирівнювання води острова зупинено.")
                return
        job["index"] = index
        if index < total:
            if index // 20000 != (index - batch) // 20000:
                self.plugin.logger.info(f"Вода острова ({job['phase']}): {index}/{total}")
            self.plugin.server.scheduler.run_task(self.plugin, self._level_tick, delay=1)
            return
        if job["phase"] == "sample":
            sea = sea_level(job["samples"])
            if sea is None:
                self._level = None
                self._mark_level_done()
                self.plugin.logger.info("Біля східного острова немає води, вирівнювати нічого.")
                return
            job["phase"] = "apply"
            job["columns"] = job["wet"]
            job["wet"] = []
            job["index"] = 0
            job["sea"] = sea
            self.plugin.logger.info(
                f"Рівень води біля острова: Y {sea}. Стовпів з водою: {len(job['columns'])}."
            )
            self.plugin.server.scheduler.run_task(self.plugin, self._level_tick, delay=1)
            return
        sea = job["sea"]
        self._level = None
        self._mark_level_done()
        self.plugin.logger.info(f"Вода біля східного острова вирівняна до Y {sea}.")

    def _mark_level_done(self) -> None:
        try:
            self._level_marker.write_text('{"done": true}\n', encoding="utf-8")
        except OSError:
            self.plugin.logger.exception("Не вдалося записати позначку рівня води")

    def _restore(self, dimension: Dimension, x: int, z: int) -> None:
        floor = self._floor_y
        for y in range(floor - 8, floor + 20):
            block = dimension.get_block_at(x, y, z)
            if not _is(block.type, _PAVED):
                continue
            block.set_type(AIR_BLOCK if y > floor else GRASS_BLOCK, False)

    def _register(self) -> None:
        dimension = self._dimension
        if dimension is None:
            self._fail("Немає виміру.")
            return
        added = 0
        removed = 0
        for platform in list(self.plugin.storage.platforms.values()):
            if platform.dimension != dimension.name or not platform.is_free:
                continue
            if platform.min_x >= SCAN_MIN_X:
                self.plugin.holograms.remove(platform.id)
                self.plugin.storage.delete_platform(platform)
                removed += 1
        ordered = sorted(self._platforms, key=lambda rect: (rect[1], rect[0], rect[3], rect[2]))
        for min_x, min_z, max_x, max_z in ordered:
            if self.plugin.storage.find_overlap(dimension.name, min_x, min_z, max_x, max_z) is not None:
                continue
            self.plugin.storage.add_platform(dimension.name, min_x, self._floor_y, min_z, max_x, max_z)
            added += 1
        self.plugin.storage.renumber_from(SCAN_MIN_X, 25)
        self.plugin.holograms.sync()
        self.plugin.logger.info(f"Східний острів готовий. Прибрано старих: {removed}. Нових платформ: {added}.")
        self._tell(self._player, tr(self._player, 'ely.privates.island_build.register.1', added))
        self._phase = ""
        self._columns = []
        self._platforms = []

    def repair(self, player: Player) -> None:
        if self.running:
            self._tell(player, tr(player, 'ely.privates.island_build.build_bridge.2'))
            return
        dimension = self._overworld()
        east = [p for p in self.plugin.storage.platforms.values() if p.is_free and p.min_x >= SCAN_MIN_X]
        if dimension is None or not east:
            self._tell(player, tr(player, 'ely.privates.island_build.build_bridge.3'))
            return
        self._player = player
        self._dimension = dimension
        self._floor_y = east[0].floor_y
        self._repair_min_x = min(p.min_x for p in east) - 40
        self._x = self._repair_min_x
        self._z = min(p.min_z for p in east) - 40
        self._repair_max_x = max(p.max_x for p in east) + 40
        self._repair_max_z = max(p.max_z for p in east) + 40
        self._bricks = set()
        self._fixed = 0
        self._phase = "repair"
        self.plugin.logger.info("Закриваю дірки в дорогах і прибираю обрізки цегли.")
        self._tell(player, tr(player, 'ely.privates.island_build.repair.1'))
        self.plugin.server.scheduler.run_task(self.plugin, self._tick, delay=1)

    def _repair_tick(self) -> None:
        dimension = self._dimension
        if dimension is None:
            self._fail("Немає виміру.")
            return
        floor = self._floor_y
        done = 0
        try:
            while done < 250 and self._z <= self._repair_max_z:
                floor_block = dimension.get_block_at(self._x, floor, self._z)
                above = dimension.get_block_at(self._x, floor + 1, self._z)
                kind = _name(floor_block.type)
                if kind == "stone_bricks":
                    self._bricks.add((self._x, self._z))
                    if _is(above.type, _SOIL):
                        above.set_type(AIR_BLOCK, False)
                        self._fixed += 1
                elif kind in _SOIL:
                    neighbors = (
                        dimension.get_block_at(self._x + 1, floor, self._z).type,
                        dimension.get_block_at(self._x - 1, floor, self._z).type,
                        dimension.get_block_at(self._x, floor, self._z + 1).type,
                        dimension.get_block_at(self._x, floor, self._z - 1).type,
                    )
                    names = [_name(block) for block in neighbors]
                    inline = (names[0] == "stone_bricks" and names[1] == "stone_bricks") or (
                        names[2] == "stone_bricks" and names[3] == "stone_bricks"
                    )
                    if inline or names.count("stone_bricks") >= 3:
                        floor_block.set_type(ROAD_BLOCK, False)
                        self._bricks.add((self._x, self._z))
                        self._fixed += 1
                        if _is(above.type, _SOIL):
                            above.set_type(AIR_BLOCK, False)
                self._x += 1
                if self._x > self._repair_max_x:
                    self._x = self._repair_min_x
                    self._z += 1
                done += 1
        except Exception:
            self.plugin.logger.exception("Не вдалося полагодити дорогу")
            self._fail("Ремонт дороги перервався.")
            return
        if self._z <= self._repair_max_z:
            self.plugin.server.scheduler.run_task(self.plugin, self._tick, delay=1)
            return
        removed = self._clear_scraps(dimension, floor)
        self.plugin.logger.info(f"Дороги: закрито дірок {self._fixed}, прибрано обрізків {removed}.")
        self._tell(
            self._player,
            tr(self._player, 'ely.privates.island_build.repair_tick.1', self._fixed, removed),
        )
        self._phase = ""
        self._bricks = set()

    def _clear_scraps(self, dimension: Dimension, floor: int) -> int:
        seen: set[tuple[int, int]] = set()
        removed = 0
        for start in list(self._bricks):
            if start in seen:
                continue
            stack = [start]
            seen.add(start)
            cells: list[tuple[int, int]] = []
            while stack:
                cell = stack.pop()
                cells.append(cell)
                x, z = cell
                for nxt in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)):
                    if nxt in self._bricks and nxt not in seen:
                        seen.add(nxt)
                        stack.append(nxt)
            if len(cells) >= 60:
                continue
            for x, z in cells:
                block = dimension.get_block_at(x, floor, z)
                if _name(block.type) == "stone_bricks":
                    block.set_type(GRASS_BLOCK, False)
                    removed += 1
        return removed

    def _fail(self, text: str) -> None:
        self.plugin.logger.error(text)
        self._tell(self._player, "§c" + text)
        self._phase = ""
        self._columns = []
        self._land = {}
