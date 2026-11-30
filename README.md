# Private Platforms — Elyzium

Claimable 20x30 platforms with flags, friends, trust and world protection.

> 🇺🇦 Приватні платформи 20x30 з прапорами, друзями та захистом світу

Part of the **Elyzium Network** plugin set by Timoxa Craft Studio (Minecraft Bedrock, [Endstone](https://github.com/EndstoneMC/endstone)).

## Features
- Claim, transfer, abandon
- Friends and per-friend permissions
- Flags: PvP, entry, fire, flight and more
- Admin wand and island builder

## Install
1. Download `endstone_privates-1.0.0-py3-none-any.whl` from the latest **Release** of this repo.
2. Put the `.whl` file into the `plugins/` folder of your Endstone server.
3. Restart the server. The config appears in `plugins/privates/config.toml` (the plugin data folder) on first start.

Requirements: Endstone 0.11+, Bedrock Dedicated Server 1.26.60+, Python 3.10+.

### Works with
- none

## Commands
- `/platforms`
- `/platforms claim`
- `/platforms home`
- `/platforms sethome`
- `/platforms info`
- `/platforms abandon`
- `/platforms friend <player: str>`
- `/platforms unfriend <player: str>`
- `/platforms accept [player: str]`
- `/platforms deny [player: str]`
- `/platforms admin`
- `/platforms wand`
- `/platforms buildisland`
- `/platforms repair`
- `/platforms bridge`

## Permissions
| Permission | Description | Default |
|---|---|---|
| `platforms.use` | Меню платформ і claim | True |
| `platforms.friend` | Система друзів | True |
| `platforms.bypass` | Обхід захисту платформ і світу | False |
| `platforms.admin` | Керування платформами: ванд, список, видалення, власники, прапори | False |

## Languages
Texts are lang keys `ely.*`: Ukrainian for players whose game is in Ukrainian, English for everyone else. Server-side texts come from the bundled `lang.json`; forms and chat texts sent as translatable keys need the **Elyzium Texts** resource pack (repo `elyzium-i18n`, or the `elyzium-leaderboards-pack` RP).


## Build from source
```bash
pip install build
python -m build --wheel
```
The wheel is written to `dist/`.

---
Private repository of Timoxa Craft Studio. Version 1.0.0.
