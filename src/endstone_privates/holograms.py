from endstone.actor import Actor, Item
from endstone.command import CommandSenderWrapper
from endstone.level import Location

from .models import Platform

HOLO_TAG = "privates_holo"
HOLO_ID_PREFIX = "privates_holo_"
HOLO_TYPE = "minecraft:armor_stand"


def is_hologram(actor: Actor) -> bool:
    try:
        return HOLO_TAG in actor.scoreboard_tags
    except RuntimeError:
        return False


def _hologram_id(actor: Actor) -> int | None:
    for tag in actor.scoreboard_tags:
        if tag.startswith(HOLO_ID_PREFIX):
            try:
                return int(tag[len(HOLO_ID_PREFIX) :])
            except ValueError:
                return None
    return None


class HologramManager:
    """Keeps one invisible, name-tagged armor stand above every platform, reconciled against the database."""

    def __init__(self, plugin, settings: dict) -> None:
        self.plugin = plugin
        self.enabled = bool(settings.get("enabled", True))
        self.show_owner = bool(settings.get("show_owner", True))
        self.free_text = str(settings.get("free_text", "§aВільна платформа"))
        self.owned_text = str(settings.get("owned_text", "§eПлатформа гравця §f{owner}"))
        self.offset_y = float(settings.get("offset_y", 1.0))
        self.interval = max(20, int(settings.get("sync_interval_ticks", 100)))
        self._task = None
        # Chunks seen loaded on the previous sync. A chunk that just loaded may not have its
        # entities yet: spawning there made a duplicate stand that was removed again later.
        self._seen_loaded: dict[str, set[tuple[int, int]]] = {}

    def start(self) -> None:
        self._task = self.plugin.server.scheduler.run_task(self.plugin, self.sync, delay=40, period=self.interval)

    def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            self._task = None

    def _text(self, platform: Platform) -> str | None:
        if platform.is_free:
            return self.free_text
        if self.show_owner:
            return self.owned_text.format(owner=platform.owner_name or "?")
        return None

    def _location(self, platform: Platform, dimension) -> Location:
        return Location(dimension, platform.center_x, platform.floor_y + self.offset_y, platform.center_z)

    def sync(self) -> None:
        server = self.plugin.server
        storage = self.plugin.storage
        found: dict[int, list[Actor]] = {}
        for dimension in server.level.dimensions:
            for actor in dimension.actors:
                if actor.type != HOLO_TYPE or not is_hologram(actor):
                    continue
                holo_id = _hologram_id(actor)
                if holo_id is None:
                    actor.remove()
                    continue
                found.setdefault(holo_id, []).append(actor)

        for holo_id, actors in found.items():
            platform = storage.platforms.get(holo_id)
            text = self._text(platform) if platform and self.enabled else None
            if text is None:
                for actor in actors:
                    actor.remove()
                continue
            keep, extras = actors[0], actors[1:]
            for actor in extras:
                actor.remove()
            if keep.name_tag != text:
                keep.name_tag = text
            target = self._location(platform, keep.dimension)
            if keep.location.distance_squared(target) > 1.0:
                keep.teleport(target)

        if not self.enabled:
            return

        spawned = False
        loaded: dict[str, set[tuple[int, int]]] = {}
        for dimension in server.level.dimensions:
            try:
                loaded[dimension.name] = {(c.x, c.z) for c in dimension.loaded_chunks}
            except Exception:
                loaded[dimension.name] = set()
        previous = self._seen_loaded
        self._seen_loaded = loaded
        for platform in storage.platforms.values():
            if platform.id in found or self._text(platform) is None:
                continue
            dimension = server.level.get_dimension(platform.dimension)
            if dimension is None:
                continue
            cx, cz = int(platform.center_x) >> 4, int(platform.center_z) >> 4
            chunk = (cx, cz)
            if chunk not in loaded.get(platform.dimension, set()) or chunk not in previous.get(platform.dimension, set()):
                continue
            self._spawn(platform, dimension)
            spawned = True

        self.sweep_drops()

        if spawned:
            server.scheduler.run_task(self.plugin, self._hide_all, delay=2)

    def _spawn(self, platform: Platform, dimension) -> None:
        try:
            actor = dimension.spawn_actor(self._location(platform, dimension), HOLO_TYPE)
        except RuntimeError as e:
            self.plugin.logger.warning(f"Не вдалося створити голограму для платформи #{platform.id}: {e}")
            return
        if actor is None:
            return
        actor.add_scoreboard_tag(HOLO_TAG)
        actor.add_scoreboard_tag(f"{HOLO_ID_PREFIX}{platform.id}")
        actor.name_tag = self._text(platform)
        actor.is_name_tag_visible = True
        actor.is_name_tag_always_visible = True

    def sweep_drops(self, only_near=None) -> int:
        """Removes armor-stand items lying at platform hologram spots (a broken or removed stand drops one)."""
        server = self.plugin.server
        storage = self.plugin.storage
        removed = 0
        for dimension in server.level.dimensions:
            try:
                actors = list(dimension.actors)
            except Exception:
                continue
            for actor in actors:
                if not isinstance(actor, Item):
                    continue
                try:
                    if str(actor.item_stack.type.id) != "minecraft:armor_stand":
                        continue
                    loc = actor.location
                except Exception:
                    continue
                spots = [only_near] if only_near is not None else [
                    (p.center_x, p.floor_y + self.offset_y, p.center_z)
                    for p in storage.platforms.values()
                    if p.dimension == dimension.name
                    and abs(p.center_x - loc.x) < 4 and abs(p.center_z - loc.z) < 4
                ]
                for x, y, z in spots:
                    if (x - loc.x) ** 2 + (z - loc.z) ** 2 <= 9 and abs(y - loc.y) <= 4:
                        try:
                            actor.remove()
                            removed += 1
                        except Exception:
                            pass
                        break
        return removed

    def on_death(self, actor) -> None:
        """A hologram stand died anyway: log what killed it and pick up its drop next tick."""
        try:
            loc = actor.location
            spot = (loc.x, loc.y, loc.z)
        except Exception:
            return
        self.plugin.logger.warning(f"Голограма платформи загинула біля {spot[0]:.0f} {spot[1]:.0f} {spot[2]:.0f}")
        self.plugin.server.scheduler.run_task(self.plugin, lambda: self.sweep_drops(spot), delay=2)

    def _hide_all(self) -> None:
        server = self.plugin.server
        silent = CommandSenderWrapper(server.command_sender, on_message=lambda _: None, on_error=lambda _: None)
        server.dispatch_command(silent, f"effect @e[type={HOLO_TYPE},tag={HOLO_TAG}] invisibility infinite 0 true")

    def remove(self, platform_id: int) -> None:
        for dimension in self.plugin.server.level.dimensions:
            for actor in dimension.actors:
                if actor.type == HOLO_TYPE and is_hologram(actor) and _hologram_id(actor) == platform_id:
                    actor.remove()
