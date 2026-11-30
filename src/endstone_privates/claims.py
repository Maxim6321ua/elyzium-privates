from endstone import Player

from .models import Platform
from .region import block_coords, find_online, is_standing_on, player_id, spawn_location
from .wand import Box
from .i18n import T, tr  # noqa: F401

COMBAT_PLUGIN = "combat_cooldown"


class ClaimService:
    def __init__(self, plugin) -> None:
        self.plugin = plugin
        self.storage = plugin.storage
        self.messages = plugin.messages

    # ---- helpers ----

    def standing_platform(self, player: Player) -> Platform | None:
        location = player.location
        x, _, z = block_coords(location)
        platform = self.storage.platform_at(location.dimension.name, x, z)
        return platform if platform and is_standing_on(platform, location) else None

    def own_platform(self, player: Player) -> Platform | None:
        return self.storage.platform_of(player_id(player))

    def free_platforms(self) -> list[Platform]:
        return sorted((p for p in self.storage.platforms.values() if p.is_free), key=lambda p: p.id)

    def combat(self):
        plugin = self.plugin.server.plugin_manager.get_plugin(COMBAT_PLUGIN)
        if plugin is None or not plugin.is_enabled or not hasattr(plugin, "request_teleport"):
            return None
        return plugin

    def teleport(self, player: Player, platform: Platform, force: bool = False) -> bool:
        """force skips the combat cooldown (admin teleports, ejection from a platform)."""
        dimension = self.plugin.server.level.get_dimension(platform.dimension)
        if dimension is None:
            return False
        location = spawn_location(platform, dimension)

        def arrived(p: Player) -> None:
            self.messages.send(p, "teleported", id=platform.id)

        combat = None if force else self.combat()
        if combat is not None:
            combat.request_teleport(player, location, arrived)
        else:
            player.teleport(location)
            arrived(player)
        return True

    def _refresh(self, platform: Platform) -> None:
        self.plugin.holograms.sync()
        self.plugin.protection.enforce(platform)

    # ---- player actions ----

    def claim(self, player: Player) -> bool:
        if self.own_platform(player) is not None:
            self.messages.send(player, "claim_already_have")
            return False
        platform = self.standing_platform(player)
        if platform is None:
            self.messages.send(player, "claim_not_on_platform")
            return False
        if not platform.is_free:
            self.messages.send(player, "claim_taken", owner=platform.owner_name)
            return False
        self.storage.set_owner(platform, player_id(player), player.name)
        self.messages.send(player, "claim_success", id=platform.id)
        player.send_title(tr(player, 'ely.privates.claims.claim.1'), f"§7#{platform.id}", 10, 50, 15)
        self._refresh(platform)
        self.teleport(player, platform)
        return True

    def home(self, player: Player) -> bool:
        platform = self.own_platform(player)
        if platform is None:
            self.messages.send(player, "no_platform")
            return False
        return self.teleport(player, platform)

    def set_home(self, player: Player) -> bool:
        """Moves the platform's teleport point to where the owner stands (only on their own platform)."""
        platform = self.own_platform(player)
        if platform is None:
            self.messages.send(player, "no_platform")
            return False
        location = player.location
        x, y, z = block_coords(location)
        here = self.storage.platform_at(location.dimension.name, x, z)
        if (
            here is None
            or here.id != platform.id
            or location.dimension.name != platform.dimension
            or y <= platform.floor_y
        ):
            self.messages.send(player, "home_not_on_platform")
            return False
        try:
            unsafe = (not player.is_on_ground) or player.is_in_water or player.is_in_lava
        except Exception:
            unsafe = False
        if unsafe:
            self.messages.send(player, "home_not_grounded")
            return False
        self.storage.set_home(platform, (location.x, location.y, location.z, location.yaw))
        self.messages.send(player, "home_set", x=x, y=y, z=z)
        return True

    def reset_home(self, player: Player) -> bool:
        platform = self.own_platform(player)
        if platform is None:
            self.messages.send(player, "no_platform")
            return False
        self.storage.set_home(platform, None)
        self.messages.send(player, "home_reset")
        return True

    def abandon(self, player: Player) -> bool:
        platform = self.own_platform(player)
        if platform is None:
            self.messages.send(player, "no_platform")
            return False
        self.storage.set_owner(platform, None, None)
        self.messages.send(player, "abandoned", id=platform.id)
        self._refresh(platform)
        return True

    def transfer(self, player: Player, target_name: str) -> bool:
        platform = self.own_platform(player)
        if platform is None:
            self.messages.send(player, "no_platform")
            return False
        target = self.storage.find_player(target_name)
        if target is None:
            self.messages.send(player, "player_unknown", name=target_name)
            return False
        target_id, name = target
        if target_id == player_id(player):
            self.messages.send(player, "transfer_self")
            return False
        if self.storage.platform_of(target_id) is not None:
            self.messages.send(player, "target_has_platform", name=name)
            return False
        self.storage.set_owner(platform, target_id, name)
        self.messages.send(player, "transferred", id=platform.id, name=name)
        online = find_online(self.plugin.server, target_id)
        if online is not None:
            self.messages.send(online, "transfer_received", id=platform.id, name=player.name)
        self._refresh(platform)
        return True

    def save_flags(self, platform: Platform, flags: dict[str, bool]) -> None:
        self.storage.set_flags(platform, flags)
        self.plugin.protection.enforce(platform)

    # ---- admin actions ----

    def create(self, box: Box) -> Platform:
        platform = self.storage.add_platform(box.dimension, box.min_x, box.y, box.min_z, box.max_x, box.max_z)
        self.plugin.holograms.sync()
        return platform

    def delete(self, platform: Platform) -> None:
        owner_id = platform.owner_id
        self.storage.delete_platform(platform)
        self.plugin.holograms.remove(platform.id)
        self._notify_lost(owner_id, platform)
        self.plugin.protection.refresh_all()

    def unclaim(self, platform: Platform) -> None:
        owner_id = platform.owner_id
        self.storage.set_owner(platform, None, None)
        self._notify_lost(owner_id, platform)
        self._refresh(platform)

    def set_owner(self, admin: Player, platform: Platform, target_name: str) -> bool:
        target = self.storage.find_player(target_name)
        if target is None:
            self.messages.send(admin, "player_unknown", name=target_name)
            return False
        target_id, name = target
        current = self.storage.platform_of(target_id)
        if current is not None and current is not platform:
            self.messages.send(admin, "target_has_platform", name=name)
            return False
        previous = platform.owner_id
        self.storage.set_owner(platform, target_id, name)
        if previous != target_id:
            self._notify_lost(previous, platform)
            online = find_online(self.plugin.server, target_id)
            if online is not None:
                self.messages.send(online, "platform_given", id=platform.id)
        self.messages.send(admin, "platform_owner_set", id=platform.id, name=name)
        self._refresh(platform)
        return True

    def _notify_lost(self, owner_id: str | None, platform: Platform) -> None:
        if owner_id is None:
            return
        online = find_online(self.plugin.server, owner_id)
        if online is not None:
            self.messages.send(online, "platform_lost", id=platform.id)
