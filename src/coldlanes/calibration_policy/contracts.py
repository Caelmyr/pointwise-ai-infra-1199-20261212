"""Shipment readiness results."""
from dataclasses import dataclass


@dataclass(frozen=True)
class ReadyLane:
    lane_id: str
    pair_count: int
    bias: str
    evidence_ids: tuple[str, ...]
    evidence: tuple[tuple[str, str, int], ...] = ()

    def payload(self) -> dict:
        return {
            "lane_id": self.lane_id,
            "pair_count": self.pair_count,
            "bias": self.bias,
            "evidence_ids": list(self.evidence_ids),
            "evidence": [
                {"pair_id": pair_id, "difference": difference, "revision": revision}
                for pair_id, difference, revision in self.evidence
            ],
        }


@dataclass(frozen=True)
class ShipmentAssessment:
    rule_version: int
    expected_lanes: tuple[str, ...]
    ready_lanes: tuple[ReadyLane, ...]
    waiting_lanes: tuple[str, ...]
    complete_ready: bool
    digest: str

    def payload(self) -> dict:
        return {
            "rule_version": self.rule_version,
            "expected_lanes": list(self.expected_lanes),
            "ready_lanes": [lane.payload() for lane in self.ready_lanes],
            "waiting_lanes": list(self.waiting_lanes),
            "complete_ready": self.complete_ready,
            "digest": self.digest,
        }

