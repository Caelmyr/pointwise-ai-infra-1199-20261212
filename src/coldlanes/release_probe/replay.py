"""Replay comparisons and bounded measurement."""
from dataclasses import replace
from decimal import Decimal
from hashlib import sha256
import json
from random import Random
from time import perf_counter
import tracemalloc

from coldlanes.pair_intake import PairRecord, normalize_pairs
from coldlanes.paired_bias import estimate_lanes


def replay_digest(records, rule_version=3, condition="transit", min_pairs=2) -> str:
    report = estimate_lanes(tuple(records), rule_version, condition, min_pairs)
    material = {
        "rule": report.rule_version,
        "lanes": report.digest_material(),
    }
    return sha256(
        json.dumps(material, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def shifted_equal(records, shift=Decimal("100")) -> bool:
    moved = tuple(
        replace(
            record,
            reference_c=None if record.reference_c is None else record.reference_c + shift,
            logger_c=None if record.logger_c is None else record.logger_c + shift,
        )
        for record in reversed(records)
    )
    return replay_digest(records) == replay_digest(moved)


def fuzz_replays(records, rounds=12, seed=17):
    baseline = replay_digest(records)
    rng = Random(seed)
    for _ in range(rounds):
        payloads = [record.payload() for record in records]
        rng.shuffle(payloads)
        payloads.extend(payloads[::max(1, len(payloads) // 7)])
        normalized = normalize_pairs(payloads).records
        if replay_digest(normalized) != baseline:
            return False
    return True


def benchmark(count=1200, runs=3):
    records = tuple(
        PairRecord(
            pair_id=f"b-{index:06d}",
            lane_id="lane-1" if index % 4 else "lane-2",
            reference_c=Decimal(index % 37 + 2),
            logger_c=Decimal(index % 37),
            revision=1,
            rule_version=3,
            condition="transit",
            valid=True,
        )
        for index in range(count)
    )
    tracemalloc.start()
    started = perf_counter()
    digests = []
    for _ in range(runs):
        digests.append(replay_digest(records))
    elapsed = perf_counter() - started
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    if len(set(digests)) != 1:
        raise AssertionError("replay digest changed between runs")
    return {
        "pairs": count,
        "runs": runs,
        "seconds": round(elapsed, 6),
        "pairs_per_second": round(count * runs / max(elapsed, 1e-9), 2),
        "peak_bytes": peak,
        "digest": digests[0],
    }

