"""Configuration value objects."""
from dataclasses import dataclass


class RuleConflict(ValueError):
    """Raised when a rule publication would overwrite a newer version."""


@dataclass(frozen=True)
class LaneConfig:
    lane_id: str
    position: int
    active: bool = True

    def payload(self) -> dict:
        return {
            "lane_id": self.lane_id,
            "position": self.position,
            "active": self.active,
        }


@dataclass(frozen=True)
class RuleConfig:
    rule_version: int
    min_pairs: int
    condition: str
    lanes: tuple[LaneConfig, ...]

    def lane_ids(self) -> tuple[str, ...]:
        return tuple(
            lane.lane_id for lane in sorted(self.lanes, key=lambda item: item.position)
            if lane.active
        )

    def payload(self) -> dict:
        return {
            "rule_version": self.rule_version,
            "min_pairs": self.min_pairs,
            "condition": self.condition,
            "lanes": [lane.payload() for lane in sorted(self.lanes, key=lambda item: item.position)],
        }


DEFAULT_RULE = RuleConfig(
    rule_version=3,
    min_pairs=2,
    condition="transit",
    lanes=(
        LaneConfig("lane-1", 1),
        LaneConfig("lane-2", 2),
    ),
)

