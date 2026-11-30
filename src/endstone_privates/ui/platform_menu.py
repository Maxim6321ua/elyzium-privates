from endstone import Player
from endstone.form import ActionForm, Dropdown, ModalForm, TextInput, Toggle

from ..flags import FLAGS, TRUSTS
from ..models import Trust
from ..region import player_id
from . import confirm, flag_label, icons, is_alive, mark, parse_response, platform_summary
from .i18n import T, tr  # noqa: F401

ADMIN_PERMISSION = "platforms.admin"


def _back_to_main(plugin):
    from .main_menu import open_main

    return lambda p: open_main(plugin, p)


def open_platform(plugin, player: Player) -> None:
    platform = plugin.claims.own_platform(player)
    if platform is None:
        plugin.messages.send(player, "no_platform")
        return
    friends = plugin.storage.friends_of(player_id(player))
    flags = "\n".join(f"§7{flag_label(key, FLAGS, player)}: {mark(platform.flag(key), player)}" for key in FLAGS)
    content = tr(player, 'ely.privates.ui.platform_menu.open_platform.7', platform_summary(plugin, platform, player), len(friends), flags)

    form = ActionForm(title=T('ely.privates.ui.platform_menu.open_platform.1'), content=content)
    form.add_button(T('ely.privates.ui.platform_menu.open_platform.2'), icon=icons.TELEPORT, on_click=lambda p: plugin.claims.home(p))
    form.add_button(T('ely.privates.ui.platform_menu.open_platform.3'), icon=icons.HERE, on_click=lambda p: open_home(plugin, p))
    form.add_button(T('ely.privates.ui.admin_menu.open_manage.3'), icon=icons.SETTINGS, on_click=lambda p: open_flags(plugin, p, platform, open_platform_back(plugin)))
    form.add_button(T('ely.privates.ui.platform_menu.open_platform.4'), icon=icons.FRIENDS, on_click=lambda p: open_trust_list(plugin, p))
    form.add_button(T('ely.privates.ui.platform_menu.open_platform.5'), icon=icons.TRANSFER, on_click=lambda p: open_transfer(plugin, p))
    form.add_button(T('ely.privates.ui.platform_menu.open_platform.6'), icon=icons.DELETE, on_click=lambda p: confirm_abandon(plugin, p))
    form.add_button(T('ely.privates.ui.friends_menu.open_friends.3'), icon=icons.BACK, on_click=_back_to_main(plugin))
    player.send_form(form)


def open_home(plugin, player: Player) -> None:
    platform = plugin.claims.own_platform(player)
    if platform is None:
        plugin.messages.send(player, "no_platform")
        return
    if platform.home is not None:
        x, y, z, _yaw = platform.home
        where = tr(player, 'ely.privates.ui.platform_menu.open_home.5', int(x // 1), int(y // 1), int(z // 1))
    else:
        where = tr(player, 'ely.privates.ui.platform_menu.open_home.6')
    content = (
        tr(player, 'ely.privates.ui.platform_menu.open_home.4', where)
    )
    form = ActionForm(title=T('ely.privates.ui.platform_menu.open_home.1'), content=content)
    form.add_button(T('ely.privates.ui.platform_menu.open_home.2'), icon=icons.CONFIRM, on_click=lambda p: plugin.claims.set_home(p))
    if platform.home is not None:
        form.add_button(T('ely.privates.ui.platform_menu.open_home.3'), icon=icons.PLATFORM, on_click=lambda p: plugin.claims.reset_home(p))
    form.add_button(T('ely.privates.ui.friends_menu.open_friends.3'), icon=icons.BACK, on_click=open_platform_back(plugin))
    player.send_form(form)


def open_platform_back(plugin):
    return lambda p: open_platform(plugin, p)


def _can_edit(plugin, player: Player, platform) -> bool:
    return plugin.access.is_owner(player, platform) or player.has_permission(ADMIN_PERMISSION)


def open_flags(plugin, player: Player, platform, back=None) -> None:
    if not _can_edit(plugin, player, platform):
        plugin.messages.send(player, "no_permission")
        return
    keys = list(FLAGS)

    def submit(p: Player, data: str) -> None:
        if not is_alive(plugin, platform) or not _can_edit(plugin, p, platform):
            return
        values = parse_response(data)
        if len(values) < len(keys):
            return
        plugin.claims.save_flags(platform, {key: bool(values[i]) for i, key in enumerate(keys)})
        plugin.messages.send(p, "flags_saved", id=platform.id)
        if back is not None:
            back(p)

    form = ModalForm(
        title=T('ely.privates.ui.platform_menu.open_flags.1', platform.id),
        controls=[Toggle(flag_label(key, FLAGS, player), platform.flag(key)) for key in keys],
        submit_button=T('ely.privates.ui.platform_menu.open_flags.2'),
        on_submit=submit,
        on_close=lambda p: back(p) if back is not None else None,
    )
    player.send_form(form)


def open_trust_list(plugin, player: Player) -> None:
    platform = plugin.claims.own_platform(player)
    if platform is None:
        plugin.messages.send(player, "no_platform")
        return
    storage = plugin.storage
    friends = sorted(storage.friends_of(player_id(player)), key=lambda fid: storage.player_name(fid).lower())
    content = tr(player, 'ely.privates.ui.platform_menu.open_trust_list.2')
    if platform.flag("friends_build"):
        content += tr(player, 'ely.privates.ui.platform_menu.open_trust_list.3')
    if not friends:
        content = tr(player, 'ely.privates.ui.platform_menu.open_trust_list.4')

    form = ActionForm(title=T('ely.privates.ui.platform_menu.open_trust_list.1'), content=content)
    for fid in friends:
        trust = storage.get_trust(platform.id, fid)
        granted = [flag_label(key, TRUSTS, player) for key in TRUSTS if trust and getattr(trust, key)]
        summary = ", ".join(granted) if granted else tr(player, 'ely.privates.ui.platform_menu.open_trust_list.5')
        form.add_button(
            f"§0{storage.player_name(fid)}\n§8{summary[:40]}",
            icon=icons.FRIEND,
            on_click=lambda p, f=fid: open_trust_edit(plugin, p, f),
        )
    form.add_button(T('ely.privates.ui.friends_menu.open_friends.3'), icon=icons.BACK, on_click=open_platform_back(plugin))
    player.send_form(form)


def open_trust_edit(plugin, player: Player, friend_id: str) -> None:
    platform = plugin.claims.own_platform(player)
    if platform is None:
        plugin.messages.send(player, "no_platform")
        return
    storage = plugin.storage
    name = storage.player_name(friend_id)
    if not storage.are_friends(player_id(player), friend_id):
        plugin.messages.send(player, "friend_not_friend", name=name)
        return
    current = storage.get_trust(platform.id, friend_id) or Trust(platform.id, friend_id)
    keys = list(TRUSTS)

    def submit(p: Player, data: str) -> None:
        own = plugin.claims.own_platform(p)
        if own is None or own.id != platform.id or not storage.are_friends(player_id(p), friend_id):
            return
        values = parse_response(data)
        if len(values) < len(keys):
            return
        trust = Trust(platform.id, friend_id, **{key: bool(values[i]) for i, key in enumerate(keys)})
        if any(getattr(trust, key) for key in keys):
            storage.set_trust(trust)
        else:
            storage.remove_trust(platform.id, friend_id)
        plugin.messages.send(p, "trust_saved", name=name)
        open_trust_list(plugin, p)

    form = ModalForm(
        title=T('ely.privates.ui.platform_menu.open_trust_edit.1', name),
        controls=[Toggle(flag_label(key, TRUSTS, player), getattr(current, key)) for key in keys],
        submit_button=T('ely.privates.ui.platform_menu.open_flags.2'),
        on_submit=submit,
        on_close=lambda p: open_trust_list(plugin, p),
    )
    player.send_form(form)


def open_transfer(plugin, player: Player) -> None:
    if plugin.claims.own_platform(player) is None:
        plugin.messages.send(player, "no_platform")
        return
    me = player_id(player)
    online = sorted((p.name for p in plugin.server.online_players if player_id(p) != me), key=str.lower)
    options = [tr(player, 'ely.privates.ui.friends_menu.open_add_friend.5')] + online

    def submit(p: Player, data: str) -> None:
        values = parse_response(data)
        if len(values) < 2:
            return
        typed = str(values[1] or "").strip()
        index = int(values[0] or 0)
        name = typed or (options[index] if 0 < index < len(options) else "")
        if not name:
            return
        confirm(
            p,
            tr(p, 'ely.privates.ui.platform_menu.submit.1'),
            tr(p, 'ely.privates.ui.platform_menu.submit.2', name),
            tr(p, 'ely.privates.ui.platform_menu.submit.3'),
            lambda q: plugin.claims.transfer(q, name),
            open_platform_back(plugin),
        )

    form = ModalForm(
        title=T('ely.privates.ui.platform_menu.open_transfer.1'),
        controls=[
            Dropdown(T('ely.privates.ui.friends_menu.open_add_friend.3'), options, 0),
            TextInput(T('ely.privates.ui.friends_menu.open_add_friend.4'), "Steve"),
        ],
        submit_button=T('ely.privates.ui.platform_menu.open_transfer.2'),
        on_submit=submit,
    )
    player.send_form(form)


def confirm_abandon(plugin, player: Player) -> None:
    platform = plugin.claims.own_platform(player)
    if platform is None:
        plugin.messages.send(player, "no_platform")
        return
    confirm(
        player,
        tr(player, 'ely.privates.ui.platform_menu.confirm_abandon.1'),
        tr(player, 'ely.privates.ui.platform_menu.confirm_abandon.2', platform.id),
        tr(player, 'ely.privates.ui.platform_menu.confirm_abandon.3'),
        lambda p: plugin.claims.abandon(p),
        open_platform_back(plugin),
    )


def open_here_info(plugin, player: Player) -> None:
    location = player.location
    platform = plugin.storage.platform_at(location.dimension.name, location.block_x, location.block_z)
    if platform is None:
        plugin.messages.send(player, "no_platform_here")
        return
    access = plugin.access
    rights = [
        (tr(player, 'ely.privates.ui.platform_menu.open_here_info.3'), access.can_enter(player, platform)),
        (tr(player, 'ely.privates.ui.platform_menu.open_here_info.4'), access.can_build(player, platform)),
        (tr(player, 'ely.privates.ui.platform_menu.open_here_info.5'), access.can_containers(player, platform)),
        (tr(player, 'ely.privates.ui.platform_menu.open_here_info.6'), access.can_interact(player, platform)),
        ("PvP", access.can_pvp(player, platform)),
    ]
    content = platform_summary(plugin, platform, player) + tr(player, 'ely.privates.ui.platform_menu.open_here_info.7') + "\n".join(
        f"§7{label}: {mark(value, player)}" for label, value in rights
    )
    form = ActionForm(title=T('ely.privates.ui.platform_menu.open_here_info.1'), content=content)
    if platform.is_free and plugin.claims.own_platform(player) is None:
        form.add_button(T('ely.privates.ui.platform_menu.open_here_info.2'), icon=icons.FREE_PLATFORM, on_click=lambda p: plugin.claims.claim(p))
    form.add_button(T('ely.privates.ui.friends_menu.open_friends.3'), icon=icons.BACK, on_click=_back_to_main(plugin))
    player.send_form(form)
