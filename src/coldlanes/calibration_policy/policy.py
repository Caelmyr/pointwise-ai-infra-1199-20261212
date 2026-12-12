"""Assess whether the complete shipment has enough paired evidence."""
from hashlib import sha256
import json

from coldlanes.paired_bias import BiasReport

from .contracts import ReadyLane, ShipmentAssessment


def _digest(rule_version: int, ready: list[ReadyLane]) -> str:
    material = {
        "rule_version": rule_version,
        "lanes": [
            {"lane_id": lane.lane_id, "bias": lane.bias, "evidence": list(lane.evidence_ids)}
            for lane in ready
        ],
    }
    encoded = json.dumps(material, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return sha256(encoded).hexdigest()


def assess_shipment(
    report: BiasReport,
    expected_lanes: tuple[str, ...],
    rule_version: int,
) -> ShipmentAssessment:
    expected = tuple(sorted(set(expected_lanes)))
    if not expected:
        raise ValueError("expected lanes are required")
    if report.rule_version != rule_version:
        raise ValueError("report and policy rule versions differ")
    by_lane = report.by_lane()
    ready = []
    waiting = []
    for lane_id in expected:
        estimate = by_lane.get(lane_id)
        if estimate is None or not estimate.ready or estimate.bias is None:
            waiting.append(lane_id)
            continue
        ready.append(ReadyLane(
            lane_id=lane_id,
            pair_count=estimate.pair_count,
            bias=format(estimate.bias, "f"),
            evidence_ids=estimate.evidence_ids,
            evidence=estimate.evidence,
        ))
    waiting.extend(sorted(set(by_lane) - set(expected)))
    waiting = sorted(waiting)
    return ShipmentAssessment(
        rule_version=rule_version,
        expected_lanes=expected,
        ready_lanes=tuple(ready),
        waiting_lanes=tuple(waiting),
        complete_ready=not waiting and len(ready) == len(expected),
        digest=_digest(rule_version, ready),
    )

