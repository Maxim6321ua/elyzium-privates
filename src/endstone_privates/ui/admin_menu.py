from endstone import Player
from endstone.form import ActionForm, ModalForm, TextInput

from . import confirm, icons, is_alive, parse_response, platform_summary
from .i18n import T, tr  # noqa: F401

ADMIN_PERMISSION = "platforms.admin"
PAGE_SIZE = 20


def _guard(plugin, player: Player) -> bool:
    if player.has_permission(ADMIN_PERMISSION):
        return True
    plugin.messages.send(player, "no_permission")
    return False


def open_admin(plugin, player: Player) -> None:
    if not _guard(plugin, player):
        return
    platforms = plugin.storage.platforms
    free = sum(1 for p in platforms.values() if p.is_free)
    selection = plugin.wand.selection(player)
    pos1 = "§f{} {} {}".format(*selection.pos1[1:]) if selection.pos1 else tr(player, 'ely.privates.ui.admin_menu.open_admin.9')
    pos2 = "§f{} {} {}".format(*selection.pos2[1:]) if selection.pos2 else tr(player, 'ely.privates.ui.admin_menu.open_admin.9')

    form = ActionForm(
        title=T('ely.privates.ui.admin_menu.open_admin.1'),
        content=(
            T('ely.privates.ui.admin_menu.open_admin.2', len(platforms), free, pos1, pos2)
        ),
    )
    form.add_button(T('ely.privates.ui.admin_menu.open_admin.3'), icon=icons.WAND, on_click=lambda p: plugin.wand.give(p))
    form.add_button(T('ely.privates.ui.admin_menu.open_admin.4'), icon=icons.PLATFORM, on_click=lambda p: _create(plugin, p))
    form.add_button(T('ely.privates.ui.admin_menu.open_admin.5'), icon=icons.HERE, on_click=lambda p: _manage_here(plugin, p))
    form.add_button(T('ely.privates.ui.admin_menu.open_admin.6'), icon=icons.LIST, on_click=lambda p: open_list(plugin, p, 0))
    form.add_button(T('ely.privates.ui.admin_menu.open_admin.7'), icon=icons.SEARCH, on_click=lambda p: _find_by_owner(plugin, p))
    form.add_button(T('ely.privates.ui.admin_menu.open_admin.8'), icon=icons.CANCEL)
    player.send_form(form)


def _create(plugin, player: Player) -> None:
    box, error = plugin.wand.validate(player)
    if error:
        plugin.messages.send(player, "wand_error", error=error)
        return
    confirm_create(plugin, player, box)


def confirm_create(plugin, player: Player, box) -> None:
    if not _guard(plugin, player):
        return
    content = (
        tr(player, 'ely.privates.ui.admin_menu.confirm_create.1', box.min_x, box.max_x, box.y, box.min_z, box.max_z)
    )
    if box.wrong_blocks:
        content += tr(player, 'ely.privates.ui.admin_menu.confirm_create.2', box.wrong_blocks, plugin.wand.floor_block)

    def create(p: Player) -> None:
        current, error = plugin.wand.validate(p)
        if error:
            plugin.messages.send(p, "wand_error", error=error)
            return
        platform = plugin.claims.create(current)
        selection = plugin.wand.selection(p)
        selection.pos1 = selection.pos2 = None
        plugin.messages.send(p, "platform_created", id=platform.id)

    confirm(player, tr(player, 'ely.privates.ui.admin_menu.confirm_create.3'), content, tr(player, 'ely.privates.ui.admin_menu.confirm_create.4'), create)


def _manage_here(plugin, player: Player) -> None:
    location = player.location
    platform = plugin.storage.platform_at(location.dimension.name, location.block_x, location.block_z)
    if platform is None:
        plugin.messages.send(player, "no_platform_here")
        return
    open_manage(plugin, player, platform)


def open_list(plugin, player: Player, page: int) -> None:
    if not _guard(plugin, player):
        return
    platforms = sorted(plugin.storage.platforms.values(), key=lambda p: p.id)
    pages = max(1, (len(platforms) + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(page, pages - 1))
    chunk = platforms[page * PAGE_SIZE : (page + 1) * PAGE_SIZE]

    form = ActionForm(title=T('ely.privates.ui.admin_menu.open_list.1', page + 1, pages), content=T('ely.privates.ui.admin_menu.open_list.2'))
    if not chunk:
        form.content = T('ely.privates.ui.admin_menu.open_list.3')
    for platform in chunk:
        owner = tr(player, 'ely.privates.ui.admin_menu.open_list.7') if platform.is_free else f"§0{platform.owner_name}"
        form.add_button(
            f"§6#{platform.id} §8| {owner}\n§8{platform.min_x} {platform.floor_y} {platform.min_z}",
            icon=icons.FREE_PLATFORM if platform.is_free else icons.PLATFORM,
            on_click=lambda p, pl=platform: open_manage(plugin, p, pl),
        )
    if page > 0:
        form.add_button(T('ely.privates.ui.admin_menu.open_list.5'), icon=icons.BACK, on_click=lambda p: open_list(plugin, p, page - 1))
    if page < pages - 1:
        form.add_button(T('ely.privates.ui.admin_menu.open_list.6'), icon=icons.LIST, on_click=lambda p: open_list(plugin, p, page + 1))
    form.add_button(T('ely.privates.ui.admin_menu.open_list.4'), icon=icons.ADMIN, on_click=lambda p: open_admin(plugin, p))
    player.send_form(form)


def _find_by_owner(plugin, player: Player) -> None:
    def submit(p: Player, data: str) -> None:
        values = parse_response(data)
        name = str(values[0]).strip() if values else ""
        if not name:
            return
        target = plugin.storage.find_player(name)
        platform = plugin.storage.platform_of(target[0]) if target else None
        if platform is None:
            plugin.messages.send(p, "friend_no_platform", name=name)
            return
        open_manage(plugin, p, platform)

    form = ModalForm(
        title=T('ely.privates.ui.admin_menu.find_by_owner.1'),
        controls=[TextInput(T('ely.privates.ui.admin_menu.find_by_owner.3'), "Steve")],
        submit_button=T('ely.privates.ui.admin_menu.find_by_owner.2'),
        on_submit=submit,
    )
    player.send_form(form)


def open_manage(plugin, player: Player, platform) -> None:
    if not _guard(plugin, player) or not is_alive(plugin, platform):
        return
    flags_on = [key for key, value in platform.flags.items() if value]
    content = platform_summary(plugin, platform, player) + tr(player, 'ely.privates.ui.admin_menu.open_manage.8', ', '.join(flags_on) or tr(player, 'ely.privates.ui.admin_menu.open_manage.9'))
    form = ActionForm(title=T('ely.privates.ui.admin_menu.open_manage.1', platform.id), content=content)
    form.add_button(T('ely.privates.ui.admin_menu.open_manage.2'), icon=icons.TELEPORT, on_click=lambda p: plugin.claims.teleport(p, platform, force=True))
    form.add_button(T('ely.privates.ui.admin_menu.open_manage.3'), icon=icons.SETTINGS, on_click=lambda p: _open_flags(plugin, p, platform))
    form.add_button(T('ely.privates.ui.admin_menu.open_manage.4'), icon=icons.OWNER, on_click=lambda p: _set_owner(plugin, p, platform))
    if not platform.is_free:
        form.add_button(T('ely.privates.ui.admin_menu.open_manage.7'), icon=icons.UNCLAIM, on_click=lambda p: _unclaim(plugin, p, platform))
    form.add_button(T('ely.privates.ui.admin_menu.open_manage.5'), icon=icons.DELETE, on_click=lambda p: _delete(plugin, p, platform))
    form.add_button(T('ely.privates.ui.admin_menu.open_manage.6'), icon=icons.BACK, on_click=lambda p: open_list(plugin, p, 0))
    player.send_form(form)


def _open_flags(plugin, player: Player, platform) -> None:
    from .platform_menu import open_flags

    open_flags(plugin, player, platform, back=lambda p: open_manage(plugin, p, platform))


def _set_owner(plugin, player: Player, platform) -> None:
    def submit(p: Player, data: str) -> None:
        if not _guard(plugin, p) or not is_alive(plugin, platform):
            return
        values = parse_response(data)
        name = str(values[0]).strip() if values else ""
        if name:
            plugin.claims.set_owner(p, platform, name)
        open_manage(plugin, p, platform)

    form = ModalForm(
        title=T('ely.privates.ui.admin_menu.set_owner.1', platform.id),
        controls=[TextInput(T('ely.privates.ui.admin_menu.set_owner.3'), "Steve", platform.owner_name or "")],
        submit_button=T('ely.privates.ui.admin_menu.set_owner.2'),
        on_submit=submit,
    )
    player.send_form(form)


def _unclaim(plugin, player: Player, platform) -> None:
    def yes(p: Player) -> None:
        if not _guard(plugin, p) or not is_alive(plugin, platform):
            return
        plugin.claims.unclaim(platform)
        plugin.messages.send(p, "platform_unclaimed", id=platform.id)
        open_manage(plugin, p, platform)

    confirm(
        player,
        tr(player, 'ely.privates.ui.admin_menu.unclaim.1'),
        tr(player, 'ely.privates.ui.admin_menu.unclaim.2', platform.id, platform.owner_name),
        tr(player, 'ely.privates.ui.admin_menu.unclaim.3'),
        yes,
        lambda p: open_manage(plugin, p, platform),
    )


def _delete(plugin, player: Player, platform) -> None:
    def yes(p: Player) -> None:
        if not _guard(plugin, p) or not is_alive(plugin, platform):
            return
        plugin.claims.delete(platform)
        plugin.messages.send(p, "platform_deleted", id=platform.id)
        open_list(plugin, p, 0)

    confirm(
        player,
        tr(player, 'ely.privates.ui.admin_menu.delete.1'),
        tr(player, 'ely.privates.ui.admin_menu.delete.2', platform.id),
        tr(player, 'ely.privates.ui.admin_menu.delete.3'),
        yes,
        lambda p: open_manage(plugin, p, platform),
    )
