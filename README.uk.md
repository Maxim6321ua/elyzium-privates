# Приватні платформи — Elyzium

[English](README.md) · **Українська**

Платформи 20x30, які можна взяти собі: прапори, друзі, дозволи й захист світу.

## Можливості
- Взяти, передати, відмовитись
- Друзі й дозволи для кожного друга
- Прапори: PvP, вхід, вогонь, політ та інші
- Ванд адміна і будівник острова

## Встановлення
1. Відкрийте **Releases** праворуч і завантажте **`endstone_privates-1.0.0-py3-none-any.whl`** з останнього релізу.
2. Скопіюйте файл `.whl` у папку `plugins/` вашого сервера [Endstone](https://github.com/EndstoneMC/endstone).
3. Перезапустіть сервер. У консолі має з’явитися `Enabling privates`.

**Вимоги:** Endstone 0.11 або новіший, Bedrock Dedicated Server 1.26.60+, Python 3.10+.

### Інші плагіни Elyzium
- Інші плагіни не потрібні.

## Команди
| Команда | Що робить | Використання |
|---|---|---|
| `/platforms` | Приватні платформи: меню, claim, друзі | `/platforms`<br>`/platforms claim`<br>`/platforms home`<br>`/platforms sethome`<br>`/platforms info`<br>`/platforms abandon`<br>`/platforms friend <player: str>`<br>`/platforms unfriend <player: str>`<br>`/platforms accept [player: str]`<br>`/platforms deny [player: str]`<br>`/platforms admin`<br>`/platforms wand`<br>`/platforms buildisland`<br>`/platforms repair`<br>`/platforms bridge` |

## Дозволи
| Дозвіл | Що дає | За замовчуванням |
|---|---|---|
| `platforms.use` | Меню платформ і claim | усі |
| `platforms.friend` | Система друзів | усі |
| `platforms.bypass` | Обхід захисту платформ і світу | ніхто (видати окремо) |
| `platforms.admin` | Керування платформами: ванд, список, видалення, власники, прапори | ніхто (видати окремо) |

Дозволи видаються будь-яким плагіном дозволів (на Elyzium — [elyzium-ranks](https://github.com/Maxim6321ua/elyzium-ranks), `/rank`).

## Налаштування
Стандартний конфіг — `src/endstone_privates/config.toml`; під час першого запуску він копіюється в `plugins/privates/config.toml` у папці сервера (правити там, потім перезапуск). Розділи/опції верхнього рівня: `platform`, `wand`, `hologram`, `world`, `teleport`, `database`, `messages`.

## Мови
Усі тексти — ключі `ely.*`: гравець з українською мовою гри бачить українську, решта — англійську. Серверні тексти беруться з `lang.json`, вшитого у wheel. Форми й перекладні повідомлення чату перекладає клієнт, тож встановіть пак ресурсів **Elyzium Texts** з [elyzium-i18n](https://github.com/Maxim6321ua/elyzium-i18n) (без нього гравці бачитимуть сирі ключі на кшталт `ely.arena.title`).

## Збірка з вихідників
```bash
pip install build
python -m build --wheel   # wheel з’явиться в dist/
```

---
Приватний репозиторій Timoxa Craft Studio (TCS). Частина набору плагінів Elyzium Network.
