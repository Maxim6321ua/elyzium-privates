from endstone import Player
from endstone.form import ActionForm, Dropdown, ModalForm, TextInput

from ..region import find_online, player_id
from . import confirm, icons, parse_response
from .i18n import T, tr  # noqa: F401


def _back_to_main(plugin):
    from .main_menu import open_main

    return lambda p: open_main(plugin, p)


def _status(plugin, pid: str, player=None) -> str:
    return tr(player, 'ely.privates.ui.friends_menu.status.1') if find_online(plugin.server, pid) is not None else tr(player, 'ely.privates.ui.friends_menu.status.2')


def open_friends(plugin, player: Player) -> None:
    storage = plugin.storage
    pid = player_id(player)
    friends = sorted(storage.friends_of(pid), key=lambda fid: storage.player_name(fid).lower())
    incoming = storage.incoming_requests(pid)

    content = tr(player, 'ely.privates.ui.friends_menu.open_friends.4', len(friends))
    if not friends:
        content += tr(player, 'ely.privates.ui.friends_menu.open_friends.5')
    form = ActionForm(title=T('ely.privates.ui.friends_menu.open_friends.1'), content=content)
    form.add_button(T('ely.privates.ui.friends_menu.open_friends.2'), icon=icons.FRIENDS, on_click=lambda p: open_add_friend(plugin, p))
    requests_label = tr(player, 'ely.privates.ui.friends_menu.open_friends.6', len(incoming)) if incoming else tr(player, 'ely.privates.ui.friends_menu.open_friends.7')
    form.add_button(requests_label, icon=icons.REQUESTS, on_click=lambda p: open_requests(plugin, p))
    for fid in friends:
        form.add_button(
            f"§0{storage.player_name(fid)}\n{_status(plugin, fid, player)}",
            icon=icons.FRIEND,
            on_click=lambda p, f=fid: open_friend(plugin, p, f),
        )
    form.add_button(T('ely.privates.ui.friends_menu.open_friends.3'), icon=icons.BACK, on_click=_back_to_main(plugin))
    player.send_form(form)


def open_add_friend(plugin, player: Player) -> None:
    storage = plugin.storage
    me = player_id(player)
    candidates = sorted(
        (p.name for p in plugin.server.online_players if player_id(p) != me and not storage.are_friends(me, player_id(p))),
        key=str.lower,
    )
    options = [tr(player, 'ely.privates.ui.friends_menu.open_add_friend.5')] + candidates

    def submit(p: Player, data: str) -> None:
        values = parse_response(data)
        if len(values) < 2:
            return
        typed = str(values[1] or "").strip()
        index = int(values[0] or 0)
        name = typed or (options[index] if 0 < index < len(options) else "")
        if name:
            plugin.friends.request(p, name)
        open_friends(plugin, p)

    form = ModalForm(
        title=T('ely.privates.ui.friends_menu.open_add_friend.1'),
        controls=[
            Dropdown(T('ely.privates.ui.friends_menu.open_add_friend.3'), options, 0),
            TextInput(T('ely.privates.ui.friends_menu.open_add_friend.4'), "Steve"),
        ],
        submit_button=T('ely.privates.ui.friends_menu.open_add_friend.2'),
        on_submit=submit,
        on_close=lambda p: open_friends(plugin, p),
    )
    player.send_form(form)


def open_requests(plugin, player: Player) -> None:
    storage = plugin.storage
    pid = player_id(player)
    incoming = storage.incoming_requests(pid)
    outgoing = storage.outgoing_requests(pid)

    if incoming:
        content = tr(player, 'ely.privates.ui.friends_menu.open_requests.3')
    else:
        content = tr(player, 'ely.privates.ui.friends_menu.open_requests.4')
    if outgoing:
        names = ", ".join(storage.player_name(o) for o in outgoing[:10])
        content += tr(player, 'ely.privates.ui.friends_menu.open_requests.5', names)

    form = ActionForm(title=T('ely.privates.ui.friends_menu.open_requests.1'), content=content)
    for from_id in incoming:
        form.add_button(
            f"§0{storage.player_name(from_id)}\n{_status(plugin, from_id, player)}",
            icon=icons.FRIEND,
            on_click=lambda p, f=from_id: _answer(plugin, p, f),
        )
    if outgoing:
        form.add_button(T('ely.privates.ui.friends_menu.open_requests.2'), icon=icons.CANCEL, on_click=lambda p: _cancel_outgoing(plugin, p))
    form.add_button(T('ely.privates.ui.friends_menu.open_friends.3'), icon=icons.BACK, on_click=lambda p: open_friends(plugin, p))
    player.send_form(form)


def _answer(plugin, player: Player, from_id: str) -> None:
    name = plugin.storage.player_name(from_id)
    form = ActionForm(title=T('ely.privates.ui.friends_menu.answer.1'), content=T('ely.privates.ui.friends_menu.answer.2', name))
    form.add_button(T('ely.privates.ui.friends_menu.answer.3'), icon=icons.CONFIRM, on_click=lambda p: (plugin.friends.accept_id(p, from_id), open_requests(plugin, p)))
    form.add_button(T('ely.privates.ui.friends_menu.answer.4'), icon=icons.CANCEL, on_click=lambda p: (plugin.friends.deny_id(p, from_id), open_requests(plugin, p)))
    form.add_button(T('ely.privates.ui.friends_menu.open_friends.3'), icon=icons.BACK, on_click=lambda p: open_requests(plugin, p))
    player.send_form(form)


def _cancel_outgoing(plugin, player: Player) -> None:
    storage = plugin.storage
    outgoing = storage.outgoing_requests(player_id(player))
    form = ActionForm(title=T('ely.privates.ui.friends_menu.cancel_outgoing.1'), content=T('ely.privates.ui.friends_menu.cancel_outgoing.2'))
    for to_id in outgoing:
        form.add_button(
            f"§0{storage.player_name(to_id)}",
            icon=icons.CANCEL,
            on_click=lambda p, t=to_id: (plugin.friends.cancel_request(p, t), _cancel_outgoing(plugin, p)),
        )
    form.add_button(T('ely.privates.ui.friends_menu.open_friends.3'), icon=icons.BACK, on_click=lambda p: open_requests(plugin, p))
    player.send_form(form)


def open_friend(plugin, player: Player, friend_id: str) -> None:
    storage = plugin.storage
    name = storage.player_name(friend_id)
    if not storage.are_friends(player_id(player), friend_id):
        plugin.messages.send(player, "friend_not_friend", name=name)
        return
    friend_platform = storage.platform_of(friend_id)
    own = plugin.claims.own_platform(player)
    content = tr(player, 'ely.privates.ui.friends_menu.open_friend.4', name, _status(plugin, friend_id, player))
    content += tr(player, 'ely.privates.ui.friends_menu.open_friend.5', friend_platform.id) if friend_platform else tr(player, 'ely.privates.ui.friends_menu.open_friend.6')

    form = ActionForm(title=f"§l{name}", content=content)
    if own is not None:
        from .platform_menu import open_trust_edit

        form.add_button(
            T('ely.privates.ui.friends_menu.open_friend.2'),
            icon=icons.SETTINGS,
            on_click=lambda p: open_trust_edit(plugin, p, friend_id),
        )
    if friend_platform is not None:
        form.add_button(T('ely.privates.ui.friends_menu.open_friend.3'), icon=icons.TELEPORT, on_click=lambda p: visit(plugin, p, friend_id))
    form.add_button(
        T('ely.privates.ui.friends_menu.open_friend.1'),
        icon=icons.DELETE,
        on_click=lambda p: confirm(
            p,
            tr(p, 'ely.privates.ui.friends_menu.open_friend.7'),
            tr(p, 'ely.privates.ui.friends_menu.open_friend.8', name),
            tr(p, 'ely.privates.ui.admin_menu.delete.3'),
            lambda q: (plugin.friends.remove(q, friend_id), open_friends(plugin, q)),
            lambda q: open_friend(plugin, q, friend_id),
        ),
    )
    form.add_button(T('ely.privates.ui.friends_menu.open_friends.3'), icon=icons.BACK, on_click=lambda p: open_friends(plugin, p))
    player.send_form(form)


def visit(plugin, player: Player, friend_id: str) -> None:
    platform = plugin.storage.platform_of(friend_id)
    if platform is None:
        plugin.messages.send(player, "friend_no_platform", name=plugin.storage.player_name(friend_id))
        return
    if not plugin.access.can_enter(player, platform):
        plugin.messages.send(player, "visit_denied")
        return
    plugin.claims.teleport(player, platform)
