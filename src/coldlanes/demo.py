"""Representative flow and observable diagnostics."""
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
    {"pair_id": "l1-a", "lane_id": "lane-1", "reference_c": "5", "logger_c": "3",
     "revision": 1, "rule_version": 3, "condition": "transit", "valid": True},
    {"pair_id": "l2-a", "lane_id": "lane-2", "reference_c": "4", "logger_c": "4",
     "revision": 1, "rule_version": 3, "condition": "transit", "valid": True},
    {"pair_id": "masked", "lane_id": "lane-2", "reference_c": "9", "logger_c": "-9",
     "revision": 1, "rule_version": 3, "condition": "transit", "valid": False},
]

SUPPLEMENT = [
    {"pair_id": "l2-b", "lane_id": "lane-2", "reference_c": "7", "logger_c": "7",
     "revision": 1, "rule_version": 3, "condition": "transit", "valid": True},
]


def sample(workbench):
    initial = workbench.ingest(EARLY)
    before = workbench.report()
    waiting = workbench.release_complete()
    supplement = workbench.ingest(SUPPLEMENT)
    after = workbench.report()
    issued = workbench.release_complete()
    certificate = issued["certificate"]
    claim = workbench.claim({
        "certificate_id": certificate["certificate_id"],
        "lane_id": "lane-2",
        "consignment_id": "shipment-42",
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
        "initial": initial,
        "before": {
            "lanes": before["bias"]["lanes"],
            "release": before["release"],
        },
        "waiting": waiting,
        "supplement": supplement,
        "after": {
            "lanes": after["bias"]["lanes"],
            "release": after["release"],
        },
        "issued": issued,
        "claim": claim,
        "invariant": shifted,
        "audit": workbench.audit(),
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
    workbench = Workbench(database)
    try:
        workbench.ingest(EARLY)
        waiting = workbench.release_complete()
        workbench.ingest(SUPPLEMENT)
        issued = workbench.release_complete()
        return {
            "waiting": waiting,
            "issued": issued,
            "certificates": workbench.certificates(),
        }
    finally:
        workbench.close()

