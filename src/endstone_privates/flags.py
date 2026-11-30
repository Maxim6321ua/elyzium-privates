FLAGS: dict[str, str] = {
    "pvp": "PvP між гравцями",
    "entry": "Вхід для гостей",
    "interact": "Двері, кнопки, важелі для всіх",
    "containers": "Скрині та контейнери для всіх",
    "pve": "Бої з мобами",
    "explosions": "Вибухи руйнують блоки",
    "fire": "Вогонь і лава",
    "flight": "Політ на платформі",
    "friends_build": "Усі друзі можуть будувати",
}

TRUSTS: dict[str, str] = {
    "can_build": "Будувати і ламати",
    "can_containers": "Відкривати скрині та контейнери",
    "can_interact": "Двері, кнопки, важелі",
    "can_pvp": "PvP навіть коли воно вимкнене",
}


def default_flags() -> dict[str, bool]:
    return {key: False for key in FLAGS}


def normalize_flags(flags: dict | None) -> dict[str, bool]:
    result = default_flags()
    for key, value in (flags or {}).items():
        if key in result:
            result[key] = bool(value)
    return result
