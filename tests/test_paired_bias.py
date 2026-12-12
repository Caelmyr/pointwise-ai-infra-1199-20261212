from decimal import Decimal
import unittest

from coldlanes.pair_intake import PairRecord
from coldlanes.paired_bias import PairedBiasService, estimate_lanes


def record(pair_id, lane, reference, logger, revision=1, rule=3, valid=True):
    return PairRecord(
        pair_id, lane, Decimal(reference), Decimal(logger),
        revision, rule, "transit", valid,
    )


class TestPairedBias(unittest.TestCase):
    def test_lane_bias_is_mean_of_paired_differences(self):
        report = estimate_lanes(
            (record("a", "lane-1", "5", "3"),
             record("b", "lane-1", "9", "6")),
            3, "transit", 2,
        )
        self.assertEqual(report.estimates[0].bias, Decimal("2.5"))

    def test_threshold_controls_readiness(self):
        report = estimate_lanes((record("a", "lane-2", "4", "4"),), 3, "transit", 2)
        self.assertFalse(report.estimates[0].ready)
        self.assertIsNone(report.estimates[0].bias)

    def test_common_shift_does_not_change_bias(self):
        rows = (record("a", "lane-1", "5", "3"), record("b", "lane-1", "8", "6"))
        moved = tuple(
            record(item.pair_id, item.lane_id, item.reference_c + 100,
                   item.logger_c + 100)
            for item in rows
        )
        left = estimate_lanes(rows, 3, "transit")
        right = estimate_lanes(moved, 3, "transit")
        self.assertEqual(left.estimates[0].bias, right.estimates[0].bias)

    def test_constant_difference_zero_spread_is_valid(self):
        report = estimate_lanes(
            (record("a", "lane-1", "5", "3"),
             record("b", "lane-1", "8", "6")),
            3, "transit",
        )
        self.assertEqual(report.estimates[0].spread, 0)
        self.assertTrue(report.estimates[0].ready)

    def test_other_rule_version_is_isolated(self):
        report = estimate_lanes(
            (record("a", "lane-1", "5", "3"),
             record("old", "lane-1", "20", "10", rule=2)),
            3, "transit",
        )
        self.assertEqual(report.estimates[0].pair_count, 1)
        self.assertEqual(report.isolated[0]["reason"], "rule-version")

    def test_masked_pair_does_not_change_count(self):
        report = estimate_lanes(
            (record("a", "lane-1", "5", "3"),
             record("bad", "lane-1", "99", "-99", valid=False)),
            3, "transit",
        )
        self.assertEqual(report.estimates[0].pair_count, 1)
        self.assertEqual(report.isolated[0]["reason"], "masked")

    def test_order_does_not_change_result(self):
        rows = (
            record("c", "lane-1", "4", "2"),
            record("a", "lane-1", "5", "3"),
            record("b", "lane-1", "6", "4"),
        )
        service = PairedBiasService()
        first = service.report(rows, 3)
        second = service.report(tuple(reversed(rows)), 3)
        self.assertEqual(first.payload(), second.payload())

    def test_all_masked_records_do_not_create_nan_lane(self):
        report = estimate_lanes(
            (record("a", "lane-1", "5", "3", valid=False),
             record("b", "lane-1", "6", "4", valid=False)),
            3, "transit",
        )
        self.assertEqual(report.estimates, ())
        self.assertEqual(report.ready_lane_ids(), ())

