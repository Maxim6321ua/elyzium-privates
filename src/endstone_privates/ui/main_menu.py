from endstone import Player
from endstone.form import ActionForm

from ..region import player_id
from . import admin_menu, friends_menu, icons, platform_menu
from .i18n import T, tr  # noqa: F401

ADMIN_PERMISSION = "platforms.admin"
FRIEND_PERMISSION = "platforms.friend"
FREE_PAGE_SIZE = 20



def open_main(plugin, player: Player) -> None:
    storage = plugin.storage
    platform = plugin.claims.own_platform(player)
    incoming = storage.incoming_requests(player_id(player))

    if platform is not None:
        content = tr(player, 'ely.privates.ui.main_menu.open_main.9', platform.id)
    else:
        content = tr(player, 'ely.privates.ui.main_menu.open_main.10')
    form = ActionForm(title=T('ely.privates.ui.main_menu.open_main.1'), content=content)

    if platform is not None:
        form.add_button(
            T('ely.privates.ui.main_menu.open_main.4', platform.id),
            icon=icons.PLATFORM,
            on_click=lambda p: platform_menu.open_platform(plugin, p),
        )
    else:
        form.add_button(
            T('ely.privates.ui.main_menu.open_main.5'),
            icon=icons.FREE_PLATFORM,
            on_click=lambda p: plugin.claims.claim(p),
        )

    if player.has_permission(FRIEND_PERMISSION):
        label = tr(player, 'ely.privates.ui.main_menu.open_main.11', len(incoming)) if incoming else tr(player, 'ely.privates.ui.main_menu.open_main.12')
        form.add_button(label, icon=icons.FRIENDS, on_click=lambda p: friends_menu.open_friends(plugin, p))

    if platform is not None:
        form.add_button(T('ely.privates.ui.main_menu.open_main.6'), icon=icons.TELEPORT, on_click=lambda p: plugin.claims.home(p))
    elif plugin.allow_tp_to_free:
        form.add_button(T('ely.privates.ui.main_menu.open_main.8'), icon=icons.FREE_LIST, on_click=lambda p: open_free(plugin, p, 0))

    form.add_button(T('ely.privates.ui.main_menu.open_main.2'), icon=icons.HERE, on_click=lambda p: platform_menu.open_here_info(plugin, p))
    form.add_button(T('ely.privates.ui.main_menu.open_main.3'), icon=icons.HELP, on_click=lambda p: open_help(plugin, p))
    if player.has_permission(ADMIN_PERMISSION):
        form.add_button(T('ely.privates.ui.main_menu.open_main.7'), icon=icons.ADMIN, on_click=lambda p: admin_menu.open_admin(plugin, p))
    player.send_form(form)


def open_free(plugin, player: Player, page: int = 0) -> None:
    free = plugin.claims.free_platforms()
    if not free:
        plugin.messages.send(player, "no_free_platforms")
        return
    pages = max(1, (len(free) + FREE_PAGE_SIZE - 1) // FREE_PAGE_SIZE)
    page = max(0, min(page, pages - 1))
    chunk = free[page * FREE_PAGE_SIZE : (page + 1) * FREE_PAGE_SIZE]
    form = ActionForm(
        title=T('ely.privates.ui.main_menu.open_free.1', page + 1, pages),
        content=T('ely.privates.ui.main_menu.open_free.2', len(free)),
    )
    for platform in chunk:
        form.add_button(
            f"§2#{platform.id}\n§8{platform.min_x} {platform.floor_y} {platform.min_z}",
            icon=icons.FREE_PLATFORM,
            on_click=lambda p, pl=platform: _go_free(plugin, p, pl),
        )
    if page > 0:
        form.add_button(T('ely.privates.ui.main_menu.open_free.3'), icon=icons.BACK, on_click=lambda p, n=page - 1: open_free(plugin, p, n))
    if page < pages - 1:
        form.add_button(
            T('ely.privates.ui.main_menu.open_free.4'), icon=icons.LIST, on_click=lambda p, n=page + 1: open_free(plugin, p, n)
        )
    form.add_button(T('ely.privates.ui.friends_menu.open_friends.3'), icon=icons.BACK, on_click=lambda p: open_main(plugin, p))
    player.send_form(form)


def _go_free(plugin, player: Player, platform) -> None:
    if not platform.is_free or plugin.storage.platforms.get(platform.id) is not platform:
        plugin.messages.send(player, "claim_taken", owner=platform.owner_name or "?")
        return
    plugin.claims.teleport(player, platform)


def open_help(plugin, player: Player) -> None:
    form = ActionForm(title=T('ely.privates.ui.main_menu.open_help.1'), content=T("ely.privates.help"))
    form.add_button(T('ely.privates.ui.friends_menu.open_friends.3'), icon=icons.BACK, on_click=lambda p: open_main(plugin, p))
    player.send_form(form)
