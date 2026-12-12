"""Estimate lane bias from paired observations."""
from decimal import Decimal

from coldlanes.pair_intake import PairRecord

from .contracts import BiasReport, LaneEstimate


def _mean(values: list[Decimal]) -> Decimal:
    return sum(values, Decimal(0)) / Decimal(len(values))


def estimate_lanes(
    records: tuple[PairRecord, ...],
    rule_version: int,
    condition: str,
    min_pairs: int = 2,
) -> BiasReport:
    if min_pairs < 1:
        raise ValueError("min_pairs must be positive")
    grouped: dict[str, list[PairRecord]] = {}
    isolated = []
    for record in records:
        if record.rule_version != rule_version:
            isolated.append({"pair_id": record.pair_id, "reason": "rule-version"})
            continue
        if record.condition != condition:
            isolated.append({"pair_id": record.pair_id, "reason": "condition"})
            continue
        if not record.valid or record.difference is None:
            isolated.append({"pair_id": record.pair_id, "reason": "masked"})
            continue
        grouped.setdefault(record.lane_id, []).append(record)
    estimates = []
    for lane_id in sorted(grouped):
        lane_records = sorted(grouped[lane_id], key=lambda item: item.pair_id)
        differences = [item.difference for item in lane_records]
        pair_count = len(differences)
        ready = pair_count >= min_pairs
        bias = _mean(differences) if ready else None
        spread = max(differences) - min(differences) if differences else None
        estimates.append(LaneEstimate(
            lane_id=lane_id,
            pair_count=pair_count,
            bias=bias,
            spread=spread,
            ready=ready,
            evidence_ids=tuple(item.pair_id for item in lane_records),
            rule_version=rule_version,
            evidence=tuple(
                (item.pair_id, format(item.difference, "f"), item.revision)
                for item in lane_records
            ),
        ))
    return BiasReport(
        rule_version=rule_version,
        condition=condition,
        estimates=tuple(estimates),
        isolated=tuple(sorted(isolated, key=lambda row: (row["reason"], row["pair_id"]))),
    )


def compare_reports(left: BiasReport, right: BiasReport) -> dict:
    left_lanes = left.by_lane()
    right_lanes = right.by_lane()
    equal = set(left_lanes) == set(right_lanes)
    max_delta = Decimal(0)
    if equal:
        for lane_id in left_lanes:
            a, b = left_lanes[lane_id], right_lanes[lane_id]
            if a.pair_count != b.pair_count or a.bias is None or b.bias is None:
                equal = equal and a.payload() == b.payload()
                continue
            max_delta = max(max_delta, abs(a.bias - b.bias))
            equal = equal and a.evidence_ids == b.evidence_ids
    return {
        "equal": equal,
        "max_abs_bias_delta": format(max_delta, "f"),
    }

