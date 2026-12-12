"""Human-readable readiness helpers built from a shipment assessment."""


def lane_states(assessment) -> tuple[dict, ...]:
    ready = {lane.lane_id: lane for lane in assessment.ready_lanes}
    rows = []
    for lane_id in assessment.expected_lanes:
        lane = ready.get(lane_id)
        if lane is None:
            rows.append({
                "lane_id": lane_id,
                "state": "waiting",
                "pair_count": 0,
                "bias": None,
            })
        else:
            rows.append({
                "lane_id": lane_id,
                "state": "ready",
                "pair_count": lane.pair_count,
                "bias": lane.bias,
            })
    return tuple(rows)


def waiting_reason(assessment) -> str:
    if assessment.complete_ready:
        return "all-lanes-ready"
    if assessment.waiting_lanes:
        return "insufficient-pairs:" + ",".join(assessment.waiting_lanes)
    return "scope-mismatch"


def validate_scope(assessment, certificate_lanes) -> bool:
    expected = set(assessment.expected_lanes)
    actual = set(certificate_lanes)
    return expected == actual and not assessment.waiting_lanes


def readiness_card(assessment) -> dict:
    return {
        "complete": assessment.complete_ready,
        "reason": waiting_reason(assessment),
        "lanes": list(lane_states(assessment)),
    }


def lane_bias_map(assessment) -> dict[str, str]:
    return {
        lane.lane_id: lane.bias
        for lane in assessment.ready_lanes
    }


def evidence_ids(assessment) -> tuple[str, ...]:
    return tuple(
        evidence_id
        for lane in assessment.ready_lanes
        for evidence_id in lane.evidence_ids
    )


def scope_label(assessment) -> str:
    return "complete:" + ",".join(assessment.expected_lanes)


def waiting_lane_count(assessment) -> int:
    return len(assessment.waiting_lanes)


def has_partial_evidence(assessment) -> bool:
    return bool(assessment.ready_lanes) and not assessment.complete_ready

