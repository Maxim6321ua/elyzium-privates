from endstone import GameMode, Player

from .db import Storage
from .models import Platform
from .region import player_id

BYPASS_PERMISSION = "platforms.bypass"


class Access:
    """Answers "may this player do X here" for every protection rule."""

    def __init__(self, storage: Storage, world_allow_interact: bool) -> None:
        self.storage = storage
        self.world_allow_interact = world_allow_interact

    def is_bypass(self, player: Player) -> bool:
        return player.has_permission(BYPASS_PERMISSION) or player.game_mode == GameMode.CREATIVE

    def _friend(self, platform: Platform, pid: str) -> bool:
        return platform.owner_id is not None and self.storage.are_friends(platform.owner_id, pid)

    def _trust(self, platform: Platform, pid: str):
        if not self._friend(platform, pid):
            return None
        return self.storage.get_trust(platform.id, pid)

    def is_owner(self, player: Player, platform: Platform) -> bool:
        return platform.owner_id is not None and platform.owner_id == player_id(player)

    def is_member(self, player: Player, platform: Platform) -> bool:
        pid = player_id(player)
        return platform.owner_id is not None and (platform.owner_id == pid or self._friend(platform, pid))

    def can_build(self, player: Player, platform: Platform) -> bool:
        if self.is_bypass(player):
            return True
        if platform.is_free:
            return False
        pid = player_id(player)
        if platform.owner_id == pid:
            return True
        if not self._friend(platform, pid):
            return False
        if platform.flag("friends_build"):
            return True
        trust = self.storage.get_trust(platform.id, pid)
        return bool(trust and trust.can_build)

    def can_containers(self, player: Player, platform: Platform) -> bool:
        if self.is_bypass(player):
            return True
        if platform.is_free:
            return False
        if platform.flag("containers") or self.is_owner(player, platform):
            return True
        trust = self._trust(platform, player_id(player))
        return bool(trust and trust.can_containers)

    def can_interact(self, player: Player, platform: Platform) -> bool:
        if self.is_bypass(player):
            return True
        if platform.is_free:
            return False
        if platform.flag("interact") or self.is_owner(player, platform):
            return True
        trust = self._trust(platform, player_id(player))
        return bool(trust and trust.can_interact)

    def can_enter(self, player: Player, platform: Platform) -> bool:
        if platform.is_free or platform.flag("entry") or self.is_bypass(player):
            return True
        return self.is_member(player, platform)

    def can_pvp(self, attacker: Player, platform: Platform) -> bool:
        if platform.flag("pvp") or self.is_bypass(attacker):
            return True
        trust = self._trust(platform, player_id(attacker))
        return bool(trust and trust.can_pvp)

    def can_hurt_mobs(self, player: Player, platform: Platform) -> bool:
        return platform.flag("pve") or self.is_bypass(player) or self.is_member(player, platform)

    # ---- position-based helpers ----

    def build_platform(self, dimension: str, x: int, y: int, z: int) -> Platform | None:
        platform = self.storage.platform_at(dimension, x, z)
        return platform if platform and platform.in_build(x, y, z) else None

    def region_platform(self, dimension: str, x: int, y: int, z: int) -> Platform | None:
        platform = self.storage.platform_at(dimension, x, z)
        return platform if platform and platform.in_region(x, y, z) else None

    def can_build_at(self, player: Player, dimension: str, x: int, y: int, z: int) -> bool:
        if self.is_bypass(player):
            return True
        platform = self.build_platform(dimension, x, y, z)
        return platform is not None and self.can_build(player, platform)

    def can_use_at(self, player: Player, dimension: str, x: int, y: int, z: int, kind: str) -> bool:
        """kind is "containers" or "interact"."""
        if self.is_bypass(player):
            return True
        platform = self.region_platform(dimension, x, y, z)
        if platform is None:
            return kind == "interact" and self.world_allow_interact
        if kind == "containers":
            return self.can_containers(player, platform)
        return self.can_interact(player, platform)
