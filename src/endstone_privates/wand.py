import time
from dataclasses import dataclass

from endstone import Player
from endstone.block import Block
from endstone.inventory import ItemStack
from endstone.level import Dimension

from .region import player_id
from .i18n import T, tr  # noqa: F401


@dataclass
class Selection:
    pos1: tuple[str, int, int, int] | None = None
    pos2: tuple[str, int, int, int] | None = None


@dataclass
class Box:
    dimension: str
    min_x: int
    y: int
    min_z: int
    max_x: int
    max_z: int
    wrong_blocks: int = 0


class WandManager:
    def __init__(self, plugin, wand_settings: dict, platform_settings: dict) -> None:
        self.plugin = plugin
        self.item_type = str(wand_settings.get("item", "minecraft:blaze_rod"))
        self.item_name = str(wand_settings.get("name", "§6Приват-ванд"))
        self.size_x = int(platform_settings.get("size_x", 20))
        self.size_z = int(platform_settings.get("size_z", 30))
        self.floor_block = str(platform_settings.get("floor_block", "minecraft:gray_concrete"))
        self._selections: dict[str, Selection] = {}
        self._last_click: dict[str, tuple[tuple, float]] = {}

    def create_item(self) -> ItemStack:
        item = ItemStack(self.item_type)
        meta = item.item_meta
        meta.display_name = self.item_name
        meta.lore = [
            "§7ЛКМ по блоку — точка 1",
            "§7ПКМ по блоку — точка 2",
            f"§7Розмір: {self.size_x} (X) × {self.size_z} (Z)",
        ]
        item.set_item_meta(meta)
        return item

    def is_wand(self, item: ItemStack | None) -> bool:
        if item is None or item.type.id != self.item_type:
            return False
        meta = item.item_meta
        return meta.has_display_name and meta.display_name == self.item_name

    def give(self, player: Player) -> None:
        player.inventory.add_item(self.create_item())
        self.plugin.messages.send(player, "wand_given")

    def selection(self, player: Player) -> Selection:
        return self._selections.setdefault(player_id(player), Selection())

    def forget(self, player: Player) -> None:
        pid = player_id(player)
        self._selections.pop(pid, None)
        self._last_click.pop(pid, None)

    def click(self, player: Player, block: Block, first: bool) -> None:
        pid = player_id(player)
        pos = (block.dimension.name, block.x, block.y, block.z)
        key = (pos, first)
        now = time.monotonic()
        last = self._last_click.get(pid)
        # Holding the button repeats the interact event; only react to new clicks.
        if last is not None and last[0] == key and now - last[1] < 0.5:
            return
        self._last_click[pid] = (key, now)

        selection = self.selection(player)
        if first:
            selection.pos1 = pos
            self.plugin.messages.send(player, "wand_pos1", x=block.x, y=block.y, z=block.z)
        else:
            selection.pos2 = pos
            self.plugin.messages.send(player, "wand_pos2", x=block.x, y=block.y, z=block.z)

        if selection.pos1 and selection.pos2:
            box, error = self.validate(player)
            if error:
                self.plugin.messages.send(player, "wand_error", error=error)
            else:
                from .ui.admin_menu import confirm_create

                confirm_create(self.plugin, player, box)

    def validate(self, player: Player) -> tuple[Box | None, str | None]:
        selection = self.selection(player)
        if not selection.pos1 or not selection.pos2:
            return None, tr(player, 'ely.privates.wand.validate.1')
        d1, x1, y1, z1 = selection.pos1
        d2, x2, y2, z2 = selection.pos2
        if d1 != d2:
            return None, tr(player, 'ely.privates.wand.validate.2')
        dimension = self.plugin.server.level.get_dimension(d1)
        if dimension is None or dimension.type != Dimension.Type.OVERWORLD:
            return None, tr(player, 'ely.privates.wand.validate.3')
        if y1 != y2:
            return None, tr(player, 'ely.privates.wand.validate.4', y1, y2)
        min_x, max_x = sorted((x1, x2))
        min_z, max_z = sorted((z1, z2))
        width, length = max_x - min_x + 1, max_z - min_z + 1
        if (width, length) != (self.size_x, self.size_z):
            hint = tr(player, 'ely.privates.wand.validate.5') if (width, length) == (self.size_z, self.size_x) else ""
            return None, (
                tr(player, 'ely.privates.wand.validate.6', width, length, self.size_x, self.size_z, hint)
            )
        overlap = self.plugin.storage.find_overlap(d1, min_x, min_z, max_x, max_z)
        if overlap is not None:
            return None, tr(player, 'ely.privates.wand.validate.7', overlap.id)

        wrong = 0
        for x in range(min_x, max_x + 1):
            for z in range(min_z, max_z + 1):
                if dimension.get_block_at(x, y1, z).type != self.floor_block:
                    wrong += 1
        return Box(d1, min_x, y1, min_z, max_x, max_z, wrong), None
