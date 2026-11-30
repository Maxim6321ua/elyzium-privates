import json
import sqlite3
import time
from pathlib import Path

from .flags import default_flags, normalize_flags
from .models import Platform, Trust

SCHEMA = """
CREATE TABLE IF NOT EXISTS players (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    name_lower  TEXT NOT NULL,
    last_seen   INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS players_name_lower ON players(name_lower);

CREATE TABLE IF NOT EXISTS platforms (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    dimension   TEXT NOT NULL,
    min_x       INTEGER NOT NULL,
    min_y       INTEGER NOT NULL,
    min_z       INTEGER NOT NULL,
    max_x       INTEGER NOT NULL,
    max_y       INTEGER NOT NULL,
    max_z       INTEGER NOT NULL,
    owner_id    TEXT UNIQUE,
    owner_name  TEXT,
    flags       TEXT NOT NULL DEFAULT '{}',
    created_at  INTEGER NOT NULL,
    claimed_at  INTEGER
);
CREATE INDEX IF NOT EXISTS platforms_box ON platforms(dimension, min_x, min_z, max_x, max_z);

CREATE TABLE IF NOT EXISTS friends (
    a           TEXT NOT NULL,
    b           TEXT NOT NULL,
    created_at  INTEGER NOT NULL,
    PRIMARY KEY (a, b)
);

CREATE TABLE IF NOT EXISTS friend_requests (
    from_id     TEXT NOT NULL,
    to_id       TEXT NOT NULL,
    created_at  INTEGER NOT NULL,
    PRIMARY KEY (from_id, to_id)
);

CREATE TABLE IF NOT EXISTS trusts (
    platform_id     INTEGER NOT NULL REFERENCES platforms(id) ON DELETE CASCADE,
    player_id       TEXT NOT NULL,
    can_build       INTEGER NOT NULL DEFAULT 0,
    can_containers  INTEGER NOT NULL DEFAULT 0,
    can_interact    INTEGER NOT NULL DEFAULT 0,
    can_pvp         INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (platform_id, player_id)
);
"""


def _pair(a: str, b: str) -> tuple[str, str]:
    return (a, b) if a < b else (b, a)


class Storage:
    """SQLite-backed storage with in-memory caches; all access happens on the server thread."""

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA foreign_keys = ON")
        self._db.execute("PRAGMA journal_mode = WAL")
        self._db.executescript(SCHEMA)
        columns = {row[1] for row in self._db.execute("PRAGMA table_info(platforms)")}
        if "home" not in columns:
            # Added 09.11.2026: owner-chosen teleport point, JSON [x, y, z, yaw].
            self._db.execute("ALTER TABLE platforms ADD COLUMN home TEXT")
        self._db.commit()

        self.platforms: dict[int, Platform] = {}
        self._by_chunk: dict[tuple[str, int, int], list[Platform]] = {}
        self._by_owner: dict[str, Platform] = {}
        self._friends: dict[str, set[str]] = {}
        self._trusts: dict[int, dict[str, Trust]] = {}
        self._names: dict[str, str] = {}
        self._load()

    def close(self) -> None:
        self._db.commit()
        self._db.close()

    def _load(self) -> None:
        for row in self._db.execute("SELECT * FROM platforms"):
            self._index(self._row_to_platform(row))
        for row in self._db.execute("SELECT a, b FROM friends"):
            self._friends.setdefault(row["a"], set()).add(row["b"])
            self._friends.setdefault(row["b"], set()).add(row["a"])
        for row in self._db.execute("SELECT * FROM trusts"):
            trust = Trust(
                platform_id=row["platform_id"],
                player_id=row["player_id"],
                can_build=bool(row["can_build"]),
                can_containers=bool(row["can_containers"]),
                can_interact=bool(row["can_interact"]),
                can_pvp=bool(row["can_pvp"]),
            )
            self._trusts.setdefault(trust.platform_id, {})[trust.player_id] = trust
        for row in self._db.execute("SELECT id, name FROM players"):
            self._names[row["id"]] = row["name"]

    @staticmethod
    def _row_to_platform(row: sqlite3.Row) -> Platform:
        try:
            flags = json.loads(row["flags"])
        except (TypeError, ValueError):
            flags = {}
        return Platform(
            id=row["id"],
            dimension=row["dimension"],
            min_x=row["min_x"],
            floor_y=row["min_y"],
            min_z=row["min_z"],
            max_x=row["max_x"],
            max_z=row["max_z"],
            owner_id=row["owner_id"],
            owner_name=row["owner_name"],
            flags=normalize_flags(flags),
            home=Storage._parse_home(row["home"] if "home" in row.keys() else None),
        )

    @staticmethod
    def _parse_home(raw) -> tuple[float, float, float, float] | None:
        if not raw:
            return None
        try:
            x, y, z, yaw = (float(v) for v in json.loads(raw))
            return (x, y, z, yaw)
        except (TypeError, ValueError):
            return None

    def set_home(self, platform: Platform, home: tuple[float, float, float, float] | None) -> None:
        platform.home = home
        raw = json.dumps([round(v, 2) for v in home]) if home else None
        self._db.execute("UPDATE platforms SET home = ? WHERE id = ?", (raw, platform.id))
        self._db.commit()

    def _index(self, platform: Platform) -> None:
        self.platforms[platform.id] = platform
        for cx, cz in platform.chunks():
            self._by_chunk.setdefault((platform.dimension, cx, cz), []).append(platform)
        if platform.owner_id:
            self._by_owner[platform.owner_id] = platform

    def _unindex(self, platform: Platform) -> None:
        self.platforms.pop(platform.id, None)
        for cx, cz in platform.chunks():
            bucket = self._by_chunk.get((platform.dimension, cx, cz))
            if bucket and platform in bucket:
                bucket.remove(platform)
        if platform.owner_id and self._by_owner.get(platform.owner_id) is platform:
            del self._by_owner[platform.owner_id]

    # ---- players ----

    def remember_player(self, player_id: str, name: str) -> None:
        self._names[player_id] = name
        self._db.execute(
            "INSERT INTO players(id, name, name_lower, last_seen) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET name = excluded.name, name_lower = excluded.name_lower, "
            "last_seen = excluded.last_seen",
            (player_id, name, name.lower(), int(time.time())),
        )
        self._db.commit()

    def find_player(self, name: str) -> tuple[str, str] | None:
        row = self._db.execute(
            "SELECT id, name FROM players WHERE name_lower = ? ORDER BY last_seen DESC LIMIT 1",
            (name.strip().lower(),),
        ).fetchone()
        return (row["id"], row["name"]) if row else None

    def player_name(self, player_id: str) -> str:
        return self._names.get(player_id, player_id)

    # ---- platforms ----

    def platform_at(self, dimension: str, x: int, z: int) -> Platform | None:
        for platform in self._by_chunk.get((dimension, x >> 4, z >> 4), ()):
            if platform.in_column(x, z):
                return platform
        return None

    def platform_of(self, player_id: str) -> Platform | None:
        return self._by_owner.get(player_id)

    def find_overlap(self, dimension: str, min_x: int, min_z: int, max_x: int, max_z: int) -> Platform | None:
        for platform in self.platforms.values():
            if platform.dimension == dimension and platform.overlaps(min_x, min_z, max_x, max_z):
                return platform
        return None

    def add_platform(self, dimension: str, min_x: int, y: int, min_z: int, max_x: int, max_z: int) -> Platform:
        flags = default_flags()
        cursor = self._db.execute(
            "INSERT INTO platforms(dimension, min_x, min_y, min_z, max_x, max_y, max_z, flags, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (dimension, min_x, y, min_z, max_x, y, max_z, json.dumps(flags), int(time.time())),
        )
        self._db.commit()
        platform = Platform(cursor.lastrowid, dimension, min_x, y, min_z, max_x, max_z, flags=flags)
        self._index(platform)
        return platform

    def renumber_from(self, min_x: int, first_id: int) -> int:
        """Gives free platforms east of min_x consecutive ids, south to north then west to east."""
        chosen = [p for p in self.platforms.values() if p.is_free and p.min_x >= min_x]
        chosen.sort(key=lambda p: (p.min_z, p.min_x, p.id))
        if not chosen:
            return 0
        for platform in chosen:
            self._unindex(platform)
            self._db.execute("UPDATE platforms SET id = ? WHERE id = ?", (-platform.id, platform.id))
            platform.id = -platform.id
        for offset, platform in enumerate(chosen):
            new_id = first_id + offset
            self._db.execute("UPDATE platforms SET id = ? WHERE id = ?", (new_id, platform.id))
            platform.id = new_id
            self._index(platform)
        self._db.execute("UPDATE sqlite_sequence SET seq = ? WHERE name = 'platforms'", (first_id + len(chosen) - 1,))
        self._db.commit()
        return len(chosen)

    def delete_platform(self, platform: Platform) -> None:
        self._db.execute("DELETE FROM platforms WHERE id = ?", (platform.id,))
        self._db.commit()
        self._trusts.pop(platform.id, None)
        self._unindex(platform)

    def set_owner(self, platform: Platform, owner_id: str | None, owner_name: str | None) -> None:
        """Changes the owner; trusts and flags belong to the previous owner, so both are reset."""
        if platform.owner_id and self._by_owner.get(platform.owner_id) is platform:
            del self._by_owner[platform.owner_id]
        platform.owner_id = owner_id
        platform.owner_name = owner_name
        platform.flags = default_flags()
        platform.home = None
        self._db.execute(
            "UPDATE platforms SET owner_id = ?, owner_name = ?, flags = ?, home = NULL, claimed_at = ? WHERE id = ?",
            (owner_id, owner_name, json.dumps(platform.flags), int(time.time()) if owner_id else None, platform.id),
        )
        self._db.execute("DELETE FROM trusts WHERE platform_id = ?", (platform.id,))
        self._db.commit()
        self._trusts.pop(platform.id, None)
        if owner_id:
            self._by_owner[owner_id] = platform

    def set_flags(self, platform: Platform, flags: dict[str, bool]) -> None:
        platform.flags = normalize_flags(flags)
        self._db.execute("UPDATE platforms SET flags = ? WHERE id = ?", (json.dumps(platform.flags), platform.id))
        self._db.commit()

    # ---- friends ----

    def friends_of(self, player_id: str) -> set[str]:
        return set(self._friends.get(player_id, ()))

    def are_friends(self, a: str, b: str) -> bool:
        return b in self._friends.get(a, ())

    def add_friend(self, a: str, b: str) -> None:
        x, y = _pair(a, b)
        self._db.execute(
            "INSERT OR IGNORE INTO friends(a, b, created_at) VALUES (?, ?, ?)", (x, y, int(time.time()))
        )
        self._db.execute(
            "DELETE FROM friend_requests WHERE (from_id = ? AND to_id = ?) OR (from_id = ? AND to_id = ?)",
            (a, b, b, a),
        )
        self._db.commit()
        self._friends.setdefault(a, set()).add(b)
        self._friends.setdefault(b, set()).add(a)

    def remove_friend(self, a: str, b: str) -> None:
        x, y = _pair(a, b)
        self._db.execute("DELETE FROM friends WHERE a = ? AND b = ?", (x, y))
        self._db.commit()
        self._friends.get(a, set()).discard(b)
        self._friends.get(b, set()).discard(a)
        for owner, other in ((a, b), (b, a)):
            platform = self.platform_of(owner)
            if platform:
                self.remove_trust(platform.id, other)

    def add_request(self, from_id: str, to_id: str) -> None:
        self._db.execute(
            "INSERT OR IGNORE INTO friend_requests(from_id, to_id, created_at) VALUES (?, ?, ?)",
            (from_id, to_id, int(time.time())),
        )
        self._db.commit()

    def remove_request(self, from_id: str, to_id: str) -> None:
        self._db.execute("DELETE FROM friend_requests WHERE from_id = ? AND to_id = ?", (from_id, to_id))
        self._db.commit()

    def has_request(self, from_id: str, to_id: str) -> bool:
        row = self._db.execute(
            "SELECT 1 FROM friend_requests WHERE from_id = ? AND to_id = ?", (from_id, to_id)
        ).fetchone()
        return row is not None

    def incoming_requests(self, player_id: str) -> list[str]:
        rows = self._db.execute(
            "SELECT from_id FROM friend_requests WHERE to_id = ? ORDER BY created_at", (player_id,)
        )
        return [row["from_id"] for row in rows]

    def outgoing_requests(self, player_id: str) -> list[str]:
        rows = self._db.execute(
            "SELECT to_id FROM friend_requests WHERE from_id = ? ORDER BY created_at", (player_id,)
        )
        return [row["to_id"] for row in rows]

    # ---- trusts ----

    def get_trust(self, platform_id: int, player_id: str) -> Trust | None:
        return self._trusts.get(platform_id, {}).get(player_id)

    def set_trust(self, trust: Trust) -> None:
        self._db.execute(
            "INSERT INTO trusts(platform_id, player_id, can_build, can_containers, can_interact, can_pvp) "
            "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(platform_id, player_id) DO UPDATE SET "
            "can_build = excluded.can_build, can_containers = excluded.can_containers, "
            "can_interact = excluded.can_interact, can_pvp = excluded.can_pvp",
            (
                trust.platform_id,
                trust.player_id,
                int(trust.can_build),
                int(trust.can_containers),
                int(trust.can_interact),
                int(trust.can_pvp),
            ),
        )
        self._db.commit()
        self._trusts.setdefault(trust.platform_id, {})[trust.player_id] = trust

    def remove_trust(self, platform_id: int, player_id: str) -> None:
        self._db.execute("DELETE FROM trusts WHERE platform_id = ? AND player_id = ?", (platform_id, player_id))
        self._db.commit()
        self._trusts.get(platform_id, {}).pop(player_id, None)
