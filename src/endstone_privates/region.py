import math
import time

from endstone import Player
from endstone.block import BlockFace
from endstone.level import Location

from .models import Platform

FACE_OFFSETS: dict[BlockFace, tuple[int, int, int]] = {
    BlockFace.DOWN: (0, -1, 0),
    BlockFace.UP: (0, 1, 0),
    BlockFace.NORTH: (0, 0, -1),
    BlockFace.SOUTH: (0, 0, 1),
    BlockFace.WEST: (-1, 0, 0),
    BlockFace.EAST: (1, 0, 0),
}

# How high above the floor a player still counts as "standing on" the platform.
STANDING_HEIGHT = 3.0


def player_id(player: Player) -> str:
    xuid = player.xuid
    return xuid if xuid else str(player.unique_id)


def find_online(server, pid: str) -> Player | None:
    for player in server.online_players:
        if player_id(player) == pid:
            return player
    return None


def block_coords(location: Location) -> tuple[int, int, int]:
    return math.floor(location.x), math.floor(location.y), math.floor(location.z)


def is_standing_on(platform: Platform, location: Location) -> bool:
    x, _, z = block_coords(location)
    height = location.y - (platform.floor_y + 1)
    return platform.in_column(x, z) and -0.5 <= height <= STANDING_HEIGHT


def spawn_location(platform: Platform, dimension) -> Location:
    if platform.home is not None:
        x, y, z, yaw = platform.home
        if platform.in_column(math.floor(x), math.floor(z)) and y > platform.floor_y:
            return Location(dimension, x, y, z, 0.0, yaw)
    # Offset from the centre so players do not land inside the hologram.
    return Location(dimension, platform.center_x + 0.5, platform.floor_y + 1, platform.center_z + 2.5)


def eject_location(platform: Platform, location: Location, blocked=None) -> Location:
    """The closest point just outside the platform's column.

    blocked(x, z) -> True for spots the player may not stand on either (a neighbour's platform: platforms
    are only 1 block apart). Such sides are skipped; if every side is blocked the nearest one is used."""
    x, z = location.x, location.z
    candidates = sorted([
        (x - platform.min_x, platform.min_x - 1.5, z),
        (platform.max_x + 1 - x, platform.max_x + 2.5, z),
        (z - platform.min_z, x, platform.min_z - 1.5),
        (platform.max_z + 1 - z, x, platform.max_z + 2.5),
    ], key=lambda c: c[0])
    pick = candidates[0]
    if blocked is not None:
        for cand in candidates:
            if not blocked(math.floor(cand[1]), math.floor(cand[2])):
                pick = cand
                break
    _, nx, nz = pick
    dimension = location.dimension
    y = location.y
    highest = dimension.get_highest_block_y_at(math.floor(nx), math.floor(nz))
    if highest > -64:
        y = max(y, highest + 1)
    return Location(dimension, nx, y, nz, location.pitch, location.yaw)


class Throttle:
    def __init__(self, seconds: float) -> None:
        self._seconds = seconds
        self._last: dict[object, float] = {}

    def ready(self, key: object) -> bool:
        now = time.monotonic()
        if now - self._last.get(key, 0.0) < self._seconds:
            return False
        self._last[key] = now
        return True

    def forget(self, predicate) -> None:
        for key in [k for k in self._last if predicate(k)]:
            del self._last[key]
