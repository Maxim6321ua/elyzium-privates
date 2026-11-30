from endstone import Player
from endstone.command import Command, CommandExecutor, CommandSender

from .ui import admin_menu, friends_menu, main_menu, platform_menu

ADMIN_PERMISSION = "platforms.admin"
FRIEND_PERMISSION = "platforms.friend"


class PlatformsCommand(CommandExecutor):
    def __init__(self, plugin) -> None:
        CommandExecutor.__init__(self)
        self.plugin = plugin

    def on_command(self, sender: CommandSender, command: Command, args: list[str]) -> bool:
        messages = self.plugin.messages
        if not isinstance(sender, Player):
            sender.send_message(messages.for_(sender, "only_players"))
            return True
        player = sender
        sub = args[0].lower() if args else ""
        rest = " ".join(args[1:]).strip() or None

        if sub in ("", "menu"):
            main_menu.open_main(self.plugin, player)
        elif sub == "claim":
            self.plugin.claims.claim(player)
        elif sub == "home":
            self.plugin.claims.home(player)
        elif sub == "sethome":
            self.plugin.claims.set_home(player)
        elif sub == "info":
            platform_menu.open_here_info(self.plugin, player)
        elif sub == "abandon":
            platform_menu.confirm_abandon(self.plugin, player)
        elif sub in ("friend", "unfriend", "accept", "deny"):
            if not player.has_permission(FRIEND_PERMISSION):
                messages.send(player, "no_permission")
            elif sub == "friend":
                if rest:
                    self.plugin.friends.request(player, rest)
                else:
                    friends_menu.open_add_friend(self.plugin, player)
            elif sub == "unfriend" and rest:
                self.plugin.friends.remove_by_name(player, rest)
            elif sub == "accept":
                self.plugin.friends.accept(player, rest)
            elif sub == "deny":
                self.plugin.friends.deny(player, rest)
            else:
                return False
        elif sub in ("admin", "wand", "buildisland", "repair", "bridge"):
            if not player.has_permission(ADMIN_PERMISSION):
                messages.send(player, "no_permission")
            elif sub == "admin":
                admin_menu.open_admin(self.plugin, player)
            elif sub == "wand":
                self.plugin.wand.give(player)
            elif sub == "repair":
                self.plugin.island.repair(player)
            elif sub == "bridge":
                self.plugin.island.build_bridge(player)
            else:
                self.plugin.island.start(player)
        else:
            messages.send(player, "unknown_subcommand")
        return True
