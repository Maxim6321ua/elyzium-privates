from dataclasses import dataclass, field


@dataclass
class Platform:
    id: int
    dimension: str
    min_x: int
    floor_y: int
    min_z: int
    max_x: int
    max_z: int
    owner_id: str | None = None
    owner_name: str | None = None
    flags: dict[str, bool] = field(default_factory=dict)
    # Teleport point set by the owner: (x, y, z, yaw). None = default spot near the centre.
    home: tuple[float, float, float, float] | None = None

    @property
    def is_free(self) -> bool:
        return self.owner_id is None

    def flag(self, key: str) -> bool:
        return bool(self.flags.get(key, False))

    def in_column(self, x: int, z: int) -> bool:
        return self.min_x <= x <= self.max_x and self.min_z <= z <= self.max_z

    def in_build(self, x: int, y: int, z: int) -> bool:
        return self.in_column(x, z) and y > self.floor_y

    def in_region(self, x: int, y: int, z: int) -> bool:
        return self.in_column(x, z) and y >= self.floor_y

    def is_floor(self, x: int, y: int, z: int) -> bool:
        return self.in_column(x, z) and y == self.floor_y

    def overlaps(self, min_x: int, min_z: int, max_x: int, max_z: int) -> bool:
        return not (max_x < self.min_x or min_x > self.max_x or max_z < self.min_z or min_z > self.max_z)

    @property
    def center_x(self) -> float:
        return (self.min_x + self.max_x + 1) / 2

    @property
    def center_z(self) -> float:
        return (self.min_z + self.max_z + 1) / 2

    def chunks(self) -> list[tuple[int, int]]:
        return [
            (cx, cz)
            for cx in range(self.min_x >> 4, (self.max_x >> 4) + 1)
            for cz in range(self.min_z >> 4, (self.max_z >> 4) + 1)
        ]


@dataclass
class Trust:
    platform_id: int
    player_id: str
    can_build: bool = False
    can_containers: bool = False
    can_interact: bool = False
    can_pvp: bool = False
