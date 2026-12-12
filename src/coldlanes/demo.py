"""Representative flow and observable diagnostics.

The sample follows the persisted ``lane-first`` strategy:

1. ``lane-1`` has three paired differences of ``2`` and is mature; ``lane-2``
   has one paired difference of ``0`` and is retained.
2. The formal release action issues a certificate for ``lane-1`` only.
   Claiming ``lane-1`` succeeds with bias ``2``; claiming ``lane-2`` is
   rejected because no certificate covers it yet.
3. A supplement gives ``lane-2`` a second pair; a second formal action issues
   a separate ``lane-2`` certificate with bias ``0`` while the ``lane-1``
   certificate stays byte-for-byte unchanged.
4. Both lanes are claimed independently; the swapped and repeated claims are
   rejected with observable reasons.
"""
from decimal import Decimal

from .release_probe import benchmark as probe_benchmark
from .release_probe import fuzz_replays
from .workbench import Workbench


EARLY = [
    {"pair_id": "l1-a", "lane_id": "lane-1", "reference_c": "5", "logger_c": "3",
     "revision": 1, "rule_version": 3, "condition": "transit", "valid": True},
    {"pair_id": "l1-b", "lane_id": "lane-1", "reference_c": "8", "logger_c": "6",
     "revision": 1, "rule_version": 3, "condition": "transit", "valid": True},
    {"pair_id": "l1-c", "lane_id": "lane-1", "reference_c": "2", "logger_c": "0",
     "revision": 1, "rule_version": 3, "condition": "transit", "valid": True},
    # exact replay of l1-a: must not raise the effective pair count
    {"pair_id": "l1-a", "lane_id": "lane-1", "reference_c": "5", "logger_c": "3",
     "revision": 1, "rule_version": 3, "condition": "transit", "valid": True},
    # lane-2 has a single pair, still below the two-pair threshold
    {"pair_id": "l2-a", "lane_id": "lane-2", "reference_c": "4", "logger_c": "4",
     "revision": 1, "rule_version": 3, "condition": "transit", "valid": True},
    # invalid placeholder: must never count as evidence
    {"pair_id": "masked", "lane_id": "lane-2", "reference_c": "9", "logger_c": "-9",
     "revision": 1, "rule_version": 3, "condition": "transit", "valid": False},
]

SUPPLEMENT = [
    {"pair_id": "l2-b", "lane_id": "lane-2", "reference_c": "7", "logger_c": "7",
     "revision": 1, "rule_version": 3, "condition": "transit", "valid": True},
]


def _attempt(workbench, certificate_id, lane_id, consignment_id):
    try:
        result = workbench.claim({
            "certificate_id": certificate_id,
            "lane_id": lane_id,
            "consignment_id": consignment_id,
        })
        return {"accepted": True, "claim": result["claim"]}
    except Exception as error:  # gateway rejections carry a machine reason
        return {
            "accepted": False,
            "reason": getattr(error, "reason", "error"),
            "message": str(error),
        }


def sample(workbench):
    """Run the lane-first chain plus the legacy complete-shipment view.

    The ``waiting``/``issued``/``claim`` keys retain the original
    complete-shipment contract so existing consumers keep working; the
    lane-first keys are the formal chain for this deployment.
    """
    initial = workbench.ingest(EARLY)
    before_report = workbench.report()
    before_prepare = workbench.prepare_release()
    before_release = workbench.release()

    # Legacy complete-shipment view (kept for regression compatibility).
    waiting = workbench.release_complete()

    lane1_certificate = before_release["issued"][0] if before_release["issued"] else None
    before_claims = []
    if lane1_certificate is not None:
        before_claims.append({
            "lane": "lane-1",
            "result": _attempt(
                workbench, lane1_certificate["certificate_id"], "lane-1", "shipment-1"
            ),
        })
        before_claims.append({
            "lane": "lane-2",
            "result": _attempt(
                workbench, lane1_certificate["certificate_id"], "lane-2", "shipment-1"
            ),
        })

    lane1_snapshot = (
        workbench.certificate(lane1_certificate["certificate_id"])
        if lane1_certificate is not None else None
    )

    supplement = workbench.ingest(SUPPLEMENT)
    after_report = workbench.report()
    after_release = workbench.release()
    issued = workbench.release_complete()
    legacy_claim = workbench.claim({
        "certificate_id": issued["certificate"]["certificate_id"],
        "lane_id": "lane-2",
        "consignment_id": "shipment-42",
    })
    certificates = workbench.certificates()
    by_lane = {
        certificate["lanes"][0]: certificate
        for certificate in certificates
        if certificate["kind"] == "lane"
    }
    lane1_after = by_lane.get("lane-1")
    lane2_after = by_lane.get("lane-2")

    after_claims = []
    if lane2_after is not None:
        after_claims.append({
            "lane": "lane-2",
            "result": _attempt(
                workbench, lane2_after["certificate_id"], "lane-2", "shipment-2"
            ),
        })

    failures = []
    if lane1_after is not None and lane2_after is not None:
        # lane-2's certificate covers lane-2 only; reaching for lane-1 fails.
        failures.append({
            "case": "swapped-lane",
            "result": _attempt(
                workbench, lane2_after["certificate_id"], "lane-1", "shipment-3"
            ),
        })
        failures.append({
            "case": "repeated-claim",
            "result": _attempt(
                workbench, lane2_after["certificate_id"], "lane-2", "shipment-3"
            ),
        })
        failures.append({
            "case": "rule-mismatch",
            "result": _attempt_rule_mismatch(workbench, lane2_after["certificate_id"]),
        })

    shifted = workbench.probe.inspect(tuple(
        record.__class__(
            pair_id=record.pair_id,
            lane_id=record.lane_id,
            reference_c=None if record.reference_c is None else record.reference_c + Decimal("100"),
            logger_c=None if record.logger_c is None else record.logger_c + Decimal("100"),
            revision=record.revision,
            rule_version=record.rule_version,
            condition=record.condition,
            valid=record.valid,
        )
        for record in workbench.records()
    )).payload()
    return {
        "strategy": workbench.strategy,
        "initial": initial,
        "before": {
            "lanes": before_report["bias"]["lanes"],
            "release": before_report["release"],
            "summary": before_report["summary"],
        },
        "before_prepare": before_prepare,
        "before_release": before_release,
        "before_claims": before_claims,
        "waiting": waiting,
        "supplement": supplement,
        "after": {
            "lanes": after_report["bias"]["lanes"],
            "release": after_report["release"],
            "summary": after_report["summary"],
        },
        "after_release": after_release,
        "after_claims": after_claims,
        "issued": issued,
        "claim": legacy_claim,
        "lane1_certificate_unchanged": lane1_snapshot == lane1_after,
        "failures": failures,
        "certificates": certificates,
        "invariant": shifted,
        "audit": workbench.audit(),
    }


def _attempt_rule_mismatch(workbench, certificate_id):
    try:
        workbench.gateway.claim({
            "certificate_id": certificate_id,
            "lane_id": "lane-2",
            "consignment_id": "shipment-4",
        }, workbench.rules.rule_version + 1)
        return {"accepted": True}
    except Exception as error:
        return {
            "accepted": False,
            "reason": getattr(error, "reason", "error"),
            "message": str(error),
        }


def fuzz(count=60, rounds=12, seed=17):
    workbench = Workbench(":memory:")
    try:
        workbench.ingest(EARLY)
        stable = fuzz_replays(workbench.records(), rounds, seed)
        return {
            "pairs": count,
            "rounds": rounds,
            "stable": stable,
            "seed": seed,
        }
    finally:
        workbench.close()


def benchmark(pairs=1200, runs=3):
    return probe_benchmark(pairs, runs)


def baseline_contract(database=":memory:"):
    """Legacy complete-shipment contract, preserved for compatibility."""
    workbench = Workbench(database)
    try:
        workbench.ingest(EARLY)
        waiting = workbench.release_complete()
        workbench.ingest(SUPPLEMENT)
        issued = workbench.release_complete()
        return {
            "strategy": workbench.strategy,
            "waiting": waiting,
            "issued": issued,
            "certificates": workbench.certificates(),
        }
    finally:
        workbench.close()
