from endstone import Player

from .i18n import lang_of
from .i18n import text as lang_text

DEFAULTS: dict[str, str] = {
    "prefix": "§8[§bПривати§8]§r ",
    "only_players": "§cЦю команду може виконати тільки гравець.",
    "no_permission": "§cУ вас немає на це прав.",
    "unknown_subcommand": "§cНевідома підкоманда. Відкрийте меню: §e/platforms",
    "claim_not_on_platform": "§cСтаньте на вільну платформу, щоб забрати її.",
    "claim_taken": "§cЦя платформа вже належить гравцю §e{owner}§c.",
    "claim_already_have": "§cУ вас вже є платформа. Можна мати лише одну.",
    "claim_success": "§aВи отримали платформу §e#{id}§a!",
    "teleported": "§aВи телепортувалися на платформу §e#{id}§a.",
    "no_platform": "§cУ вас немає платформи. Станьте на вільну та введіть §e/platforms claim§c.",
    "abandoned": "§eВи відмовилися від платформи §6#{id}§e.",
    "player_unknown": "§cГравця §e{name}§c не знайдено (він має хоча б раз зайти на сервер).",
    "transfer_self": "§cНе можна передати платформу самому собі.",
    "target_has_platform": "§cУ гравця §e{name}§c вже є платформа.",
    "transferred": "§aПлатформу §e#{id}§a передано гравцю §e{name}§a.",
    "transfer_received": "§aГравець §e{name}§a передав вам платформу §e#{id}§a.",
    "deny_build": "§cТут не можна будувати.",
    "deny_break": "§cТут не можна ламати блоки.",
    "deny_interact": "§cВи не можете цим користуватися тут.",
    "deny_container": "§cВи не можете відкривати контейнери тут.",
    "deny_entry": "§cВхід на цю платформу заборонено.",
    "deny_pvp": "§cPvP тут вимкнено.",
    "deny_fire": "§cВогонь тут заборонено.",
    "deny_mobs": "§cВи не можете атакувати мобів тут.",
    "enter_free": "§aВільна платформа §7— §e/platforms claim",
    "enter_owned": "§eПлатформа гравця §f{owner}",
    "ejected": "§cВас переміщено: вхід на платформу заборонено.",
    "friend_self": "§cНе можна додати себе в друзі.",
    "friend_already": "§eВи вже друзі з §f{name}§e.",
    "friend_request_exists": "§eЗапит гравцю §f{name}§e вже надіслано.",
    "friend_request_sent": "§aЗапит у друзі надіслано гравцю §e{name}§a.",
    "friend_request_received": "§e{name}§a хоче додати вас у друзі: §7/platforms accept {name}§a або меню §e/platforms",
    "friend_no_request": "§cНемає запиту від §e{name}§c.",
    "friend_no_requests": "§eУ вас немає вхідних запитів у друзі.",
    "friend_choose": "§eУ вас кілька запитів. Вкажіть нік: §7/platforms accept <нік>",
    "friend_added": "§aТепер ви друзі з §e{name}§a!",
    "friend_denied": "§eЗапит від §f{name}§e відхилено.",
    "friend_request_denied": "§e{name}§c відхилив ваш запит у друзі.",
    "friend_removed": "§eГравця §f{name}§e видалено з друзів.",
    "friend_removed_you": "§e{name}§c видалив вас із друзів.",
    "friend_not_friend": "§cГравець §e{name}§c не у вас у друзях.",
    "flags_saved": "§aПрапори платформи §e#{id}§a збережено.",
    "trust_saved": "§aДозволи для §e{name}§a збережено.",
    "wand_given": "§aВи отримали ванд. §7ЛКМ по блоку — точка 1, ПКМ — точка 2.",
    "wand_pos1": "§dТочка 1: §f{x} {y} {z}",
    "wand_pos2": "§dТочка 2: §f{x} {y} {z}",
    "wand_error": "§c{error}",
    "wand_incomplete": "§cСпочатку виберіть обидві точки вандом.",
    "platform_created": "§aПлатформу §e#{id}§a створено. Вона вільна для гравців.",
    "platform_deleted": "§eПлатформу §6#{id}§e видалено.",
    "platform_unclaimed": "§eПлатформу §6#{id}§e звільнено.",
    "platform_owner_set": "§aВласник платформи §e#{id}§a тепер §e{name}§a.",
    "platform_lost": "§cАдміністратор забрав у вас платформу §e#{id}§c.",
    "platform_given": "§aАдміністратор видав вам платформу §e#{id}§a.",
    "no_platform_here": "§cВи не стоїте на платформі.",
    "home_not_on_platform": "§cТочку телепорту можна поставити лише на своїй платформі. Станьте на неї і спробуйте ще раз.",
    "home_not_grounded": "§cСтаньте на блок: не в повітрі, не у воді чи лаві.",
    "home_set": "§aТочку телепорту платформи перенесено сюди: §f{x} {y} {z}§a. Сюди тепер телепортує «Додому» і друзів.",
    "home_reset": "§eТочку телепорту повернуто на стандартне місце біля центру платформи.",
    "no_free_platforms": "§eВільних платформ зараз немає.",
    "visit_denied": "§cВи не можете відвідати цю платформу.",
    "friend_no_platform": "§cУ гравця §e{name}§c немає платформи.",
}


class Messages:
    def __init__(self, overrides: dict | None = None) -> None:
        self._texts = dict(DEFAULTS)
        for key, value in (overrides or {}).items():
            if isinstance(value, str):
                self._texts[key] = value

    def get(self, key: str, lang: str = "uk", **kwargs) -> str:
        """Ukrainian comes from config.toml [messages] (or DEFAULTS); other languages from the lang
        files, key ely.privates.msg.<key> (same {name} placeholders)."""
        text = self._texts.get(key, key)
        if lang != "uk":
            lang_key = f"ely.privates.msg.{key}"
            value = lang_text(lang, lang_key)
            if value != lang_key:
                text = value
        try:
            return text.format(**kwargs)
        except (KeyError, IndexError, ValueError):
            return text

    def for_(self, player, key: str, **kwargs) -> str:
        return self.get(key, lang_of(player), **kwargs)

    def send(self, player: Player, key: str, **kwargs) -> None:
        lang = lang_of(player)
        player.send_message(self.get("prefix", lang) + self.get(key, lang, **kwargs))

    def tip(self, player: Player, key: str, **kwargs) -> None:
        player.send_tip(self.get(key, lang_of(player), **kwargs))
