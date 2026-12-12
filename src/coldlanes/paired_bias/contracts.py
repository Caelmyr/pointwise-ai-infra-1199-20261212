"""Paired-bias result objects."""
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class LaneEstimate:
    lane_id: str
    pair_count: int
    bias: Decimal | None
    spread: Decimal | None
    ready: bool
    evidence_ids: tuple[str, ...]
    rule_version: int
    # (pair_id, difference_text, revision) for every valid observation that
    # contributed to this estimate.  Certificates bind this exact snapshot.
    evidence: tuple[tuple[str, str, int], ...] = ()

    def payload(self) -> dict:
        return {
            "lane_id": self.lane_id,
            "pair_count": self.pair_count,
            "bias": None if self.bias is None else format(self.bias, "f"),
            "spread": None if self.spread is None else format(self.spread, "f"),
            "ready": self.ready,
            "evidence_ids": list(self.evidence_ids),
            "rule_version": self.rule_version,
        }

    def concise(self) -> dict:
        return {
            "lane": self.lane_id,
            "count": self.pair_count,
            "bias": None if self.bias is None else format(self.bias, "f"),
            "ready": self.ready,
        }


@dataclass(frozen=True)
class BiasReport:
    rule_version: int
    condition: str
    estimates: tuple[LaneEstimate, ...]
    isolated: tuple[dict, ...] = ()

    def by_lane(self) -> dict[str, LaneEstimate]:
        return {estimate.lane_id: estimate for estimate in self.estimates}

    def payload(self) -> dict:
        return {
            "rule_version": self.rule_version,
            "condition": self.condition,
            "lanes": [estimate.payload() for estimate in self.estimates],
            "isolated": list(self.isolated),
        }

    def digest_material(self) -> list[dict]:
        return [
            {
                "lane": estimate.lane_id,
                "count": estimate.pair_count,
                "bias": None if estimate.bias is None else format(estimate.bias, "f"),
                "evidence": list(estimate.evidence_ids),
            }
            for estimate in self.estimates
        ]

    def ready_lane_ids(self) -> tuple[str, ...]:
        return tuple(
            estimate.lane_id for estimate in self.estimates if estimate.ready
        )

    def short_view(self) -> list[dict]:
        return [estimate.concise() for estimate in self.estimates]

