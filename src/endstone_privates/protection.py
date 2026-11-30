from endstone import GameMode, Player
from endstone.actor import Actor
from endstone.block import Block, BlockFace
from endstone.event import (
    ActorDamageEvent,
    ActorDeathEvent,
    ActorExplodeEvent,
    BlockBreakEvent,
    BlockExplodeEvent,
    BlockFormEvent,
    BlockFromToEvent,
    BlockGrowEvent,
    BlockPistonExtendEvent,
    BlockPistonRetractEvent,
    BlockPlaceEvent,
    EventPriority,
    PlayerInteractActorEvent,
    PlayerInteractEvent,
    PlayerJoinEvent,
    PlayerMoveEvent,
    PlayerQuitEvent,
    PlayerTeleportEvent,
    ServerLoadEvent,
    event_handler,
)

from .holograms import is_hologram
from .models import Platform
from .region import FACE_OFFSETS, Throttle, block_coords, eject_location, player_id
from .i18n import T, tr  # noqa: F401

ADMIN_PERMISSION = "platforms.admin"

CONTAINER_KEYWORDS = (
    "chest",
    "barrel",
    "shulker_box",
    "furnace",
    "smoker",
    "hopper",
    "dispenser",
    "dropper",
    "brewing_stand",
    "frame",
    "jukebox",
    "lectern",
    "chiseled_bookshelf",
    "decorated_pot",
    "crafter",
    "beacon",
    "campfire",
    "cauldron",
    "flower_pot",
    "composter",
    "vault",
)
INTERACT_KEYWORDS = (
    "door",
    "fence_gate",
    "button",
    "lever",
    "bell",
    "noteblock",
    "repeater",
    "comparator",
    "daylight_detector",
    "cake",
    "respawn_anchor",
    "sign",
    "anvil",
    "beehive",
    "bee_nest",
    "lodestone",
    "dragon_egg",
    "copper_bulb",
)
FIRE_ITEMS = {"flint_and_steel", "fire_charge", "lava_bucket"}
PLACE_ITEMS = {"armor_stand", "end_crystal", "painting", "frame", "glow_frame"}
MODIFY_ITEMS = {
    "bone_meal",
    "shears",
    "honeycomb",
    "brush",
    "ender_eye",
    "glass_bottle",
    "ink_sac",
    "glow_ink_sac",
    "lead",
    "potion",
    "splash_potion",
}
PASSABLE = {"minecraft:air", "minecraft:water", "minecraft:flowing_water", "minecraft:lava", "minecraft:flowing_lava"}
FIRE_BLOCKS = {"minecraft:fire", "minecraft:soul_fire"}
PISTON_REACH = 13
# Trees grow as one structure (no per-block event to cancel), so a tree planted near the edge can put
# logs and leaves outside the platform, where nobody may break blocks. Its owner (or anyone who may
# build on a platform close by) may clear such tree blocks outside every platform within this reach.
TREE_REACH = 8
TREE_KEYWORDS = (
    "_log", "_wood", "leaves", "vine", "mangrove_roots", "mangrove_propagule", "mushroom_block",
    "mushroom_stem", "bee_nest", "cocoa", "pale_hanging_moss", "pale_moss_carpet", "_stem", "_hyphae",
    "wart_block", "shroomlight",
)


def is_tree_part(block_type: str) -> bool:
    name = block_type.split(":", 1)[-1]
    return any(keyword in name for keyword in TREE_KEYWORDS)


def classify_block(block_type: str) -> str | None:
    name = block_type.split(":", 1)[-1]
    if name == "ender_chest":
        return None
    if any(keyword in name for keyword in CONTAINER_KEYWORDS):
        return "containers"
    if name == "bed" or name.endswith("_bed") or any(keyword in name for keyword in INTERACT_KEYWORDS):
        return "interact"
    return None


def classify_item(item_type: str) -> str | None:
    name = item_type.split(":", 1)[-1]
    if name in FIRE_ITEMS:
        return "fire"
    if name == "milk_bucket":
        return None
    if (
        name in PLACE_ITEMS
        or "bucket" in name
        or "spawn_egg" in name
        or "minecart" in name
        or name.endswith("boat")
        or name.endswith("raft")
    ):
        return "place"
    if name in MODIFY_ITEMS or name.endswith(("_hoe", "_shovel", "_axe", "_dye")):
        return "modify"
    return None


class ProtectionListener:
    def __init__(self, plugin) -> None:
        self.plugin = plugin
        self.storage = plugin.storage
        self.access = plugin.access
        self.messages = plugin.messages
        self._current: dict[str, int | None] = {}
        self._flight: set[str] = set()
        self._throttle = Throttle(1.5)

    # ---- shared helpers ----

    def _deny(self, player: Player, key: str) -> None:
        if self._throttle.ready((player_id(player), key)):
            self.messages.tip(player, key)

    def _actor_region(self, actor: Actor) -> Platform | None:
        location = actor.location
        x, y, z = block_coords(location)
        return self.access.region_platform(location.dimension.name, x, y, z)

    def _region_key(self, dimension: str, x: int, y: int, z: int):
        platform = self.storage.platform_at(dimension, x, z)
        if platform is None:
            return "world"
        if platform.in_build(x, y, z):
            return platform.id
        return ("locked", platform.id)

    def _later(self, task, delay: int = 1) -> None:
        self.plugin.server.scheduler.run_task(self.plugin, task, delay=delay)

    def _is_admin_wand(self, player: Player, item) -> bool:
        return item is not None and self.plugin.wand.is_wand(item) and player.has_permission(ADMIN_PERMISSION)

    # ---- blocks ----

    @event_handler(priority=EventPriority.LOW)
    def on_block_break(self, event: BlockBreakEvent) -> None:
        player = event.player
        block = event.block
        if self._is_admin_wand(player, player.inventory.item_in_main_hand):
            event.cancel()
            self.plugin.wand.click(player, block, first=True)
            return
        allowed = self.access.can_build_at(player, block.dimension.name, block.x, block.y, block.z)
        if not allowed and self._tree_overhang(player, block):
            allowed = True
        if not allowed:
            event.cancel()
            self._deny(player, "deny_break")

    def _tree_overhang(self, player: Player, block: Block) -> bool:
        """A tree block that grew outside every platform, next to a platform the player may build on."""
        if not is_tree_part(block.type):
            return False
        dimension, x, z = block.dimension.name, block.x, block.z
        if self.storage.platform_at(dimension, x, z) is not None:
            return False
        reach = TREE_REACH
        for platform in self.storage.platforms.values():
            if platform.dimension != dimension:
                continue
            if not platform.overlaps(x - reach, z - reach, x + reach, z + reach):
                continue
            if self.access.can_build(player, platform):
                return True
        return False

    @event_handler(priority=EventPriority.LOW)
    def on_block_place(self, event: BlockPlaceEvent) -> None:
        player = event.player
        # Every position the placement touches must be buildable: the placed block, the block it replaces
        # and the captured placed state (a block next to the platform edge must not slip through).
        targets = {(event.block.x, event.block.y, event.block.z)}
        for extra in (event.block_replaced, event.block_placed_state):
            try:
                targets.add((extra.x, extra.y, extra.z))
            except Exception:
                pass
        dimension = event.block.dimension.name
        allowed = all(self.access.can_build_at(player, dimension, x, y, z) for x, y, z in targets)
        if not allowed:
            event.cancel()
            self._deny(player, "deny_build")

    @event_handler(priority=EventPriority.LOW)
    def on_interact(self, event: PlayerInteractEvent) -> None:
        player = event.player
        item = event.item if event.has_item else None
        action = event.action
        left = action == PlayerInteractEvent.Action.LEFT_CLICK_BLOCK
        right = action == PlayerInteractEvent.Action.RIGHT_CLICK_BLOCK

        if self._is_admin_wand(player, item):
            event.cancel()
            if event.has_block and (left or right):
                self.plugin.wand.click(player, event.block, first=left)
            return

        if not event.has_block or self.access.is_bypass(player):
            return

        block = event.block
        dimension = block.dimension.name
        x, y, z = block.x, block.y, block.z
        kind = classify_block(block.type)

        if left:
            # Punching an item frame takes the item out of it.
            if kind == "containers" and "frame" in block.type:
                if not self.access.can_use_at(player, dimension, x, y, z, kind):
                    event.cancel()
                    self._deny(player, "deny_container")
            return
        if not right:
            return

        if kind is not None and not self.access.can_use_at(player, dimension, x, y, z, kind):
            event.cancel()
            self._deny(player, "deny_container" if kind == "containers" else "deny_interact")
            return

        if item is None:
            return
        item_kind = classify_item(item.type.id)
        if item_kind is None:
            return
        if item_kind == "modify":
            if not self.access.can_build_at(player, dimension, x, y, z):
                event.cancel()
                self._deny(player, "deny_build")
            return

        dx, dy, dz = FACE_OFFSETS.get(event.block_face, (0, 0, 0))
        tx, ty, tz = x + dx, y + dy, z + dz
        if not self.access.can_build_at(player, dimension, tx, ty, tz):
            event.cancel()
            self._deny(player, "deny_build")
            return
        if item_kind == "fire":
            platform = self.access.build_platform(dimension, tx, ty, tz)
            if platform is None or not platform.flag("fire"):
                event.cancel()
                self._deny(player, "deny_fire")

    @event_handler(priority=EventPriority.LOW)
    def on_interact_actor(self, event: PlayerInteractActorEvent) -> None:
        actor = event.actor
        if is_hologram(actor):
            event.cancel()
            return
        player = event.player
        if self.access.is_bypass(player):
            return
        platform = self._actor_region(actor)
        if platform is None:
            return
        actor_type = actor.type
        if actor_type == "minecraft:armor_stand" or "minecart" in actor_type or "boat" in actor_type:
            allowed = self.access.can_containers(player, platform)
            key = "deny_container"
        else:
            allowed = self.access.can_interact(player, platform)
            key = "deny_interact"
        if not allowed:
            event.cancel()
            self._deny(player, key)

    # ---- combat ----

    @event_handler(priority=EventPriority.LOW)
    def on_damage(self, event: ActorDamageEvent) -> None:
        victim = event.actor
        if is_hologram(victim):
            event.cancel()
            return
        try:
            attacker = event.damage_source.actor
        except RuntimeError:
            attacker = None
        attacker_player = attacker if isinstance(attacker, Player) else None
        victim_platform = self._actor_region(victim)

        if isinstance(victim, Player):
            if attacker_player is not None:
                if attacker_player.unique_id == victim.unique_id:
                    return
                # A fight that already started goes on: running onto a no-PvP platform is not a shelter.
                if self._in_combat(victim) and self._in_combat(attacker_player):
                    return
                for platform in (victim_platform, self._actor_region(attacker_player)):
                    if platform is not None and not self.access.can_pvp(attacker_player, platform):
                        event.cancel()
                        self._deny(attacker_player, "deny_pvp")
                        return
            elif attacker is not None and victim_platform is not None and not victim_platform.flag("pve"):
                event.cancel()
            return

        if attacker_player is not None and victim_platform is not None:
            if not self.access.can_hurt_mobs(attacker_player, victim_platform):
                event.cancel()
                self._deny(attacker_player, "deny_mobs")

    @event_handler(priority=EventPriority.MONITOR)
    def on_actor_death(self, event: ActorDeathEvent) -> None:
        if is_hologram(event.actor):
            try:
                cause = str(event.damage_source.type)
            except Exception:
                cause = "?"
            self.plugin.logger.warning(f"Причина смерті голограми: {cause}")
            self.plugin.holograms.on_death(event.actor)

    # ---- world mechanics ----

    def _filter_explosion(self, blocks: list[Block]) -> list[Block]:
        kept = []
        for block in blocks:
            key = self._region_key(block.dimension.name, block.x, block.y, block.z)
            if key == "world":
                if not self.plugin.protect_world_explosions:
                    kept.append(block)
            elif isinstance(key, int):
                platform = self.storage.platforms.get(key)
                if platform is not None and platform.flag("explosions"):
                    kept.append(block)
        return kept

    @event_handler(priority=EventPriority.LOW)
    def on_actor_explode(self, event: ActorExplodeEvent) -> None:
        blocks = event.block_list
        kept = self._filter_explosion(blocks)
        if len(kept) != len(blocks):
            event.block_list = kept

    @event_handler(priority=EventPriority.LOW)
    def on_block_explode(self, event: BlockExplodeEvent) -> None:
        blocks = event.block_list
        kept = self._filter_explosion(blocks)
        if len(kept) != len(blocks):
            event.block_list = kept

    def _piston_allowed(self, piston: Block, direction: BlockFace, extend: bool) -> bool:
        dimension = piston.dimension.name
        origin = self._region_key(dimension, piston.x, piston.y, piston.z)
        dx, dy, dz = FACE_OFFSETS.get(direction, (0, 0, 0))
        positions = []
        if extend:
            for i in range(1, PISTON_REACH + 1):
                positions.append((piston.x + dx * i, piston.y + dy * i, piston.z + dz * i))
                if piston.get_relative(dx * i, dy * i, dz * i).type in PASSABLE:
                    break
        else:
            positions = [(piston.x + dx * i, piston.y + dy * i, piston.z + dz * i) for i in (1, 2)]
        for x, y, z in positions:
            key = self._region_key(dimension, x, y, z)
            if isinstance(key, tuple) or key != origin:
                return False
        return True

    @event_handler(priority=EventPriority.LOW)
    def on_piston_extend(self, event: BlockPistonExtendEvent) -> None:
        if not self._piston_allowed(event.block, event.direction, extend=True):
            event.cancel()

    @event_handler(priority=EventPriority.LOW)
    def on_piston_retract(self, event: BlockPistonRetractEvent) -> None:
        if not self._piston_allowed(event.block, event.direction, extend=False):
            event.cancel()

    @event_handler(priority=EventPriority.LOW)
    def on_liquid_flow(self, event: BlockFromToEvent) -> None:
        source, target = event.block, event.to_block
        dimension = source.dimension.name
        a = self.access.build_platform(dimension, source.x, source.y, source.z)
        b = self.access.build_platform(dimension, target.x, target.y, target.z)
        if (a.id if a else None) != (b.id if b else None):
            event.cancel()

    def _check_fire_spread(self, event) -> None:
        if event.new_state.type not in FIRE_BLOCKS:
            return
        block = event.block
        platform = self.access.build_platform(block.dimension.name, block.x, block.y, block.z)
        if platform is None or not platform.flag("fire"):
            event.cancel()

    @event_handler(priority=EventPriority.LOW)
    def on_block_form(self, event: BlockFormEvent) -> None:
        self._check_fire_spread(event)

    @event_handler(priority=EventPriority.LOW)
    def on_block_grow(self, event: BlockGrowEvent) -> None:
        self._check_fire_spread(event)

    # ---- movement, entry, flight ----

    def _check_move(self, event: PlayerMoveEvent, teleport: bool) -> None:
        player = event.player
        to = event.to_location
        x, y, z = block_coords(to)
        platform = self.access.region_platform(to.dimension.name, x, y, z)
        pid = player_id(player)

        if platform is not None and not self.access.can_enter(player, platform):
            event.cancel()
            origin = event.from_location
            fx, fy, fz = block_coords(origin)
            from_platform = self.access.region_platform(origin.dimension.name, fx, fy, fz)
            if not teleport and from_platform is not None and from_platform.id == platform.id:
                self._later(lambda: self.eject(player, platform))
            else:
                self._deny(player, "deny_entry")
            return

        new_id = platform.id if platform else None
        if self._current.get(pid, -1) != new_id:
            self._current[pid] = new_id
            self._entered(player, platform)

    @event_handler(priority=EventPriority.HIGH, ignore_cancelled=True)
    def on_move(self, event: PlayerMoveEvent) -> None:
        self._check_move(event, teleport=False)

    @event_handler(priority=EventPriority.HIGH, ignore_cancelled=True)
    def on_teleport(self, event: PlayerTeleportEvent) -> None:
        self._check_move(event, teleport=True)

    def _entered(self, player: Player, platform: Platform | None) -> None:
        if platform is not None:
            if platform.is_free:
                self.messages.tip(player, "enter_free")
            elif not self.access.is_owner(player, platform):
                self.messages.tip(player, "enter_owned", owner=platform.owner_name)
        self.apply_flight(player, platform)

    def apply_flight(self, player: Player, platform: Platform | None) -> None:
        pid = player_id(player)
        if self.access.is_bypass(player) or player.game_mode == GameMode.SPECTATOR:
            self._flight.discard(pid)
            return
        wanted = platform is not None and platform.flag("flight") and self.access.can_enter(player, platform)
        if wanted:
            if not player.allow_flight:
                player.allow_flight = True
                self._flight.add(pid)
        elif pid in self._flight:
            self._flight.discard(pid)
            player.allow_flight = False

    def _in_combat(self, player: Player) -> bool:
        combat = self.plugin.claims.combat()
        if combat is None or not hasattr(combat, "is_in_combat"):
            return False
        try:
            return bool(combat.is_in_combat(player))
        except Exception:
            return False

    def eject(self, player: Player, platform: Platform) -> None:
        if not player.is_valid:
            return
        # Always push out just past the edge, never teleport home (owner, 16.11.2026: walking into a closed
        # platform sent players back to their own one). The side next to another closed platform is skipped.
        location = player.location
        dimension = location.dimension.name

        def blocked(bx: int, bz: int) -> bool:
            other = self.storage.platform_at(dimension, bx, bz)
            return other is not None and not self.access.can_enter(player, other)

        player.teleport(eject_location(platform, location, blocked))
        self.messages.send(player, "ejected")

    def _reevaluate(self, player: Player) -> None:
        platform = self._actor_region(player)
        self._current[player_id(player)] = platform.id if platform else None
        if platform is not None and not self.access.can_enter(player, platform):
            self.eject(player, platform)
            return
        self.apply_flight(player, platform)

    def enforce(self, platform: Platform) -> None:
        """Re-applies entry and flight rules to everyone standing on the platform after a change."""
        for player in self.plugin.server.online_players:
            current = self._actor_region(player)
            if current is not None and current.id == platform.id:
                self._reevaluate(player)

    def refresh_all(self) -> None:
        for player in self.plugin.server.online_players:
            self._reevaluate(player)

    def on_player_ready(self, player: Player) -> None:
        if not player.is_valid:
            return
        self.storage.remember_player(player_id(player), player.name)
        self._reevaluate(player)
        incoming = self.storage.incoming_requests(player_id(player))
        if incoming:
            names = ", ".join(self.storage.player_name(pid) for pid in incoming[:5])
            player.send_message(tr(player, 'ely.privates.protection.on_player_ready.1', self.messages.for_(player, 'prefix'), names))

    @event_handler
    def on_server_load(self, event: ServerLoadEvent) -> None:
        if self.plugin.claims.combat() is not None:
            self.plugin.logger.info("Бойовий кулдаун підключено: телепорти чекатимуть кінця бою.")

    @event_handler
    def on_join(self, event: PlayerJoinEvent) -> None:
        player = event.player
        self.storage.remember_player(player_id(player), player.name)
        self._later(lambda: self.on_player_ready(player), delay=20)

    @event_handler
    def on_quit(self, event: PlayerQuitEvent) -> None:
        player = event.player
        pid = player_id(player)
        self._current.pop(pid, None)
        self._flight.discard(pid)
        self._throttle.forget(lambda key: isinstance(key, tuple) and key[0] == pid)
        self.plugin.wand.forget(player)
