from pathlib import Path

from endstone.plugin import Plugin

from .access import Access
from .claims import ClaimService
from .commands import PlatformsCommand
from .db import Storage
from .friends import FriendService
from .holograms import HologramManager
from .island_build import IslandBuilder
from .messages import Messages
from .mobguard import MobGuard
from .protection import ProtectionListener
from .wand import WandManager

__all__ = ["PrivatesPlugin"]


def _section(config, name: str) -> dict:
    value = config.get(name) if config is not None else None
    return dict(value) if value is not None else {}


class PrivatesPlugin(Plugin):
    prefix = "Privates"
    api_version = "0.11"

    commands = {
        "platforms": {
            "description": "ely.cmd.platforms",
            "usages": [
                "/platforms",
                "/platforms claim",
                "/platforms home",
                "/platforms sethome",
                "/platforms info",
                "/platforms abandon",
                "/platforms friend <player: str>",
                "/platforms unfriend <player: str>",
                "/platforms accept [player: str]",
                "/platforms deny [player: str]",
                "/platforms admin",
                "/platforms wand",
                "/platforms buildisland",
                "/platforms repair",
                "/platforms bridge",
            ],
            "permissions": ["platforms.use"],
        }
    }

    permissions = {
        "platforms.use": {
            "description": "Меню платформ і claim",
            "default": True,
        },
        "platforms.friend": {
            "description": "Система друзів",
            "default": True,
        },
        "platforms.bypass": {
            "description": "Обхід захисту платформ і світу",
            "default": False,
        },
        "platforms.admin": {
            "description": "Керування платформами: ванд, список, видалення, власники, прапори",
            "default": False,
            "children": {
                "platforms.use": True,
                "platforms.friend": True,
                "platforms.bypass": True,
            },
        },
    }

    def on_enable(self) -> None:
        self.save_default_config()
        config = self.config

        self.messages = Messages(_section(config, "messages"))
        database = _section(config, "database")
        self.storage = Storage(Path(self.data_folder) / str(database.get("file", "privates.db")))

        world = _section(config, "world")
        self.access = Access(self.storage, bool(world.get("allow_interact", True)))
        self.protect_world_explosions = bool(world.get("protect_explosions", True))
        self.allow_tp_to_free = bool(_section(config, "teleport").get("allow_tp_to_free", True))

        self.holograms = HologramManager(self, _section(config, "hologram"))
        self.wand = WandManager(self, _section(config, "wand"), _section(config, "platform"))
        self.claims = ClaimService(self)
        self.friends = FriendService(self)
        self.protection = ProtectionListener(self)
        self.island = IslandBuilder(self)
        self.island.start_level_water()

        self.register_events(self.protection)
        self.mobguard = MobGuard(self)
        self.register_events(self.mobguard)
        self.mobguard.start()
        self.get_command("platforms").executor = PlatformsCommand(self)
        self.holograms.start()

        for player in self.server.online_players:
            self.protection.on_player_ready(player)

        self.logger.info(f"Завантажено платформ: {len(self.storage.platforms)}")

    def on_disable(self) -> None:
        holograms = getattr(self, "holograms", None)
        if holograms is not None:
            holograms.stop()
        self.server.scheduler.cancel_tasks(self)
        storage = getattr(self, "storage", None)
        if storage is not None:
            storage.close()
