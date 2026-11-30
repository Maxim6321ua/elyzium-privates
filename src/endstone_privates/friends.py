from endstone import Player

from .region import find_online, player_id


class FriendService:
    def __init__(self, plugin) -> None:
        self.plugin = plugin
        self.storage = plugin.storage
        self.messages = plugin.messages

    def _notify(self, pid: str, key: str, **kwargs) -> None:
        online = find_online(self.plugin.server, pid)
        if online is not None:
            self.messages.send(online, key, **kwargs)

    def request(self, player: Player, target_name: str) -> bool:
        target = self.storage.find_player(target_name)
        if target is None:
            self.messages.send(player, "player_unknown", name=target_name)
            return False
        target_id, name = target
        pid = player_id(player)
        if target_id == pid:
            self.messages.send(player, "friend_self")
            return False
        if self.storage.are_friends(pid, target_id):
            self.messages.send(player, "friend_already", name=name)
            return False
        if self.storage.has_request(target_id, pid):
            return self._accept(player, target_id, name)
        if self.storage.has_request(pid, target_id):
            self.messages.send(player, "friend_request_exists", name=name)
            return False
        self.storage.add_request(pid, target_id)
        self.messages.send(player, "friend_request_sent", name=name)
        self._notify(target_id, "friend_request_received", name=player.name)
        return True

    def _resolve_incoming(self, player: Player, from_name: str | None) -> tuple[str, str] | None:
        incoming = self.storage.incoming_requests(player_id(player))
        if not incoming:
            self.messages.send(player, "friend_no_requests")
            return None
        if not from_name:
            if len(incoming) > 1:
                self.messages.send(player, "friend_choose")
                return None
            return incoming[0], self.storage.player_name(incoming[0])
        target = self.storage.find_player(from_name)
        if target is None or target[0] not in incoming:
            self.messages.send(player, "friend_no_request", name=from_name)
            return None
        return target

    def accept(self, player: Player, from_name: str | None = None) -> bool:
        target = self._resolve_incoming(player, from_name)
        if target is None:
            return False
        return self._accept(player, *target)

    def accept_id(self, player: Player, from_id: str) -> bool:
        if not self.storage.has_request(from_id, player_id(player)):
            self.messages.send(player, "friend_no_request", name=self.storage.player_name(from_id))
            return False
        return self._accept(player, from_id, self.storage.player_name(from_id))

    def _accept(self, player: Player, from_id: str, name: str) -> bool:
        self.storage.add_friend(player_id(player), from_id)
        self.messages.send(player, "friend_added", name=name)
        self._notify(from_id, "friend_added", name=player.name)
        return True

    def deny(self, player: Player, from_name: str | None = None) -> bool:
        target = self._resolve_incoming(player, from_name)
        if target is None:
            return False
        return self.deny_id(player, target[0])

    def deny_id(self, player: Player, from_id: str) -> bool:
        name = self.storage.player_name(from_id)
        self.storage.remove_request(from_id, player_id(player))
        self.messages.send(player, "friend_denied", name=name)
        self._notify(from_id, "friend_request_denied", name=player.name)
        return True

    def cancel_request(self, player: Player, to_id: str) -> None:
        self.storage.remove_request(player_id(player), to_id)

    def remove(self, player: Player, friend_id: str) -> bool:
        pid = player_id(player)
        name = self.storage.player_name(friend_id)
        if not self.storage.are_friends(pid, friend_id):
            self.messages.send(player, "friend_not_friend", name=name)
            return False
        self.storage.remove_friend(pid, friend_id)
        self.messages.send(player, "friend_removed", name=name)
        self._notify(friend_id, "friend_removed_you", name=player.name)
        for owner in (pid, friend_id):
            platform = self.storage.platform_of(owner)
            if platform is not None:
                self.plugin.protection.enforce(platform)
        return True

    def remove_by_name(self, player: Player, name: str) -> bool:
        target = self.storage.find_player(name)
        if target is None:
            self.messages.send(player, "player_unknown", name=name)
            return False
        return self.remove(player, target[0])
