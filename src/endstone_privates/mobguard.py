"""Keeps hostile mobs off platforms.

A platform whose owner turned on the "pve" flag (fights with mobs) is left alone. On every other
platform hostile mobs do not spawn, and those that walk or fly in are put back just outside the
edge (or removed when there is no safe ground outside: water-free void, a neighbouring platform).
"""

import math

from endstone import Player
from endstone.actor import Mob
from endstone.event import ActorSpawnEvent, EventPriority, event_handler
from endstone.level import Location

HOSTILE = frozenset({
    "minecraft:zombie", "minecraft:husk", "minecraft:drowned", "minecraft:zombie_villager",
    "minecraft:zombie_villager_v2", "minecraft:skeleton", "minecraft:stray", "minecraft:bogged",
    "minecraft:parched", "minecraft:wither_skeleton", "minecraft:creeper", "minecraft:spider",
    "minecraft:cave_spider", "minecraft:enderman", "minecraft:witch", "minecraft:slime",
    "minecraft:magma_cube", "minecraft:phantom", "minecraft:silverfish", "minecraft:endermite",
    "minecraft:pillager", "minecraft:vindicator", "minecraft:evoker", "minecraft:vex",
    "minecraft:ravager", "minecraft:blaze", "minecraft:ghast", "minecraft:hoglin", "minecraft:zoglin",
    "minecraft:piglin_brute", "minecraft:guardian", "minecraft:elder_guardian", "minecraft:breeze",
    "minecraft:creaking", "minecraft:shulker",
})

# How far above the floor a mob still counts as being on the platform (phantoms fly high).
ABOVE = 48
SWEEP_TICKS = 20


def mob_type(actor) -> str:
    try:
        kind = actor.type
        text = str(getattr(kind, "id", None) or kind).strip().lower()
    except Exception:
        return ""
    if text and ":" not in text:
        text = "minecraft:" + text
    return text


class MobGuard:
    def __init__(self, plugin) -> None:
        self.plugin = plugin
        self.storage = plugin.storage
        self.pushed = 0
        self.removed = 0

    def start(self) -> None:
        self.plugin.server.scheduler.run_task(self.plugin, self.sweep, delay=100, period=SWEEP_TICKS)

    def hostile(self, actor) -> bool:
        if actor is None or isinstance(actor, Player) or not isinstance(actor, Mob):
            return False
        if mob_type(actor) not in HOSTILE:
            return False
        try:
            tags = [str(tag) for tag in actor.scoreboard_tags]
        except Exception:
            tags = []
        # Arena and other plugin mobs are managed by their own plugins.
        if any(tag.startswith("arena") or tag.startswith("npc") for tag in tags):
            return False
        try:
            if actor.name_tag:  # named by a player: leave it to the owner
                return False
        except Exception:
            pass
        return True

    def guarded(self, location: Location):
        try:
            dimension = location.dimension.name
        except Exception:
            return None
        x, y, z = math.floor(location.x), math.floor(location.y), math.floor(location.z)
        platform = self.storage.platform_at(dimension, x, z)
        if platform is None or platform.flag("pve"):
            return None
        if not (platform.floor_y - 1 <= y <= platform.floor_y + ABOVE):
            return None
        return platform

    @event_handler(priority=EventPriority.HIGH)
    def on_spawn(self, event: ActorSpawnEvent) -> None:
        actor = event.actor
        if not self.hostile(actor):
            return
        try:
            location = actor.location
        except Exception:
            return
        if self.guarded(location) is not None:
            event.cancel()

    def sweep(self) -> None:
        level = self.plugin.server.level
        try:
            dimensions = list(level.dimensions)
        except Exception:
            return
        names = {platform.dimension for platform in self.storage.platforms.values()}
        for dimension in dimensions:
            if dimension.name not in names:
                continue
            try:
                actors = list(dimension.actors)
            except Exception:
                continue
            for actor in actors:
                if not self.hostile(actor):
                    continue
                try:
                    if not actor.is_valid or actor.is_dead:
                        continue
                    location = actor.location
                except Exception:
                    continue
                platform = self.guarded(location)
                if platform is not None:
                    self._push_out(actor, platform, location)

    def _push_out(self, actor, platform, location: Location) -> None:
        x, z = location.x, location.z
        candidates = [
            (x - platform.min_x, platform.min_x - 2.5, z),
            (platform.max_x + 1 - x, platform.max_x + 3.5, z),
            (z - platform.min_z, x, platform.min_z - 2.5),
            (platform.max_z + 1 - z, x, platform.max_z + 3.5),
        ]
        dimension = location.dimension
        for _, nx, nz in sorted(candidates, key=lambda c: c[0]):
            if self.storage.platform_at(dimension.name, math.floor(nx), math.floor(nz)) is not None:
                continue
            try:
                ground = dimension.get_highest_block_y_at(math.floor(nx), math.floor(nz))
            except Exception:
                continue
            if ground <= -64:
                continue
            try:
                actor.teleport(Location(dimension, nx, ground + 1, nz))
                self.pushed += 1
                return
            except Exception:
                continue
        try:
            actor.remove()
            self.removed += 1
        except Exception:
            pass
