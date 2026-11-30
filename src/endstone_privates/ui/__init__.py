import json

from endstone import Player
from endstone.form import ActionForm
from .i18n import T, lang_of, text, tr  # noqa: F401
from .i18n import T, tr  # noqa: F401


def flag_label(key: str, labels: dict, player=None) -> str:
    """Flag/trust names: Ukrainian from flags.py, other languages ely.privates.flag.<key>."""
    lang = lang_of(player)
    if lang == "uk":
        return labels[key]
    lang_key = f"ely.privates.flag.{key}"
    value = text(lang, lang_key)
    return labels[key] if value == lang_key else value


def parse_response(data: str) -> list:
    try:
        values = json.loads(data)
    except (TypeError, ValueError):
        return []
    return values if isinstance(values, list) else []


def mark(value: bool, player=None) -> str:
    return tr(player, 'ely.privates.ui.__init__.mark.1') if value else tr(player, 'ely.privates.ui.__init__.mark.2')


def confirm(player: Player, title: str, content: str, yes_text: str, on_yes, on_no=None) -> None:
    form = ActionForm(title=title, content=content)
    from . import icons

    form.add_button(yes_text, icon=icons.CONFIRM, on_click=on_yes)
    form.add_button(T('ely.privates.ui.__init__.confirm.1'), icon=icons.CANCEL, on_click=on_no or (lambda p: None))
    player.send_form(form)


def platform_summary(plugin, platform, player=None) -> str:
    owner = platform.owner_name if not platform.is_free else tr(player, 'ely.privates.ui.__init__.platform_summary.2')
    return (
        tr(player, 'ely.privates.ui.__init__.platform_summary.1', platform.id, owner, platform.min_x, platform.max_x, platform.floor_y, platform.min_z, platform.max_z)
    )


def is_alive(plugin, platform) -> bool:
    return plugin.storage.platforms.get(platform.id) is platform
