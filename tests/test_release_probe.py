from decimal import Decimal
import unittest

from coldlanes.pair_intake import PairRecord
from coldlanes.release_probe import (
    benchmark,
    cross_probe,
    flatten,
    fuzz_replays,
    partition,
    shift_pair,
    shifted_equal,
)


def rows():
    return tuple(
        PairRecord(
            f"p-{index}", "lane-1", Decimal(index + 2), Decimal(index),
            1, 3, "transit", True,
        )
        for index in range(4)
    )


class TestReleaseProbe(unittest.TestCase):
    def test_common_shift_preserves_differences(self):
        self.assertTrue(cross_probe(rows(), Decimal("100")))

    def test_partition_flatten_round_trip(self):
        original = rows()
        self.assertEqual(flatten(partition(original, (1, 2))), original)

    def test_shift_equal_compares_reports(self):
        self.assertTrue(shifted_equal(rows()))

    def test_reorder_and_replay_is_stable(self):
        self.assertTrue(fuzz_replays(rows(), rounds=4, seed=9))

    def test_small_benchmark_is_deterministic(self):
        result = benchmark(20, 2)
        self.assertEqual(result["pairs"], 20)
        self.assertGreater(result["pairs_per_second"], 0)

    def test_invalid_partition_size_is_rejected(self):
        with self.assertRaises(ValueError):
            partition(rows(), (-1,))

    def test_single_axis_shift_changes_pair_signal(self):
        shifted = shift_pair(rows()[0], Decimal("1"), Decimal("0"))
        self.assertNotEqual(shifted.difference, rows()[0].difference)

