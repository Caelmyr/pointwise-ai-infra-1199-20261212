from decimal import Decimal
import unittest

from coldlanes.calibration_policy import CalibrationPolicy
from coldlanes.calibration_policy.readiness import readiness_card, validate_scope
from coldlanes.paired_bias import BiasReport, LaneEstimate


def lane(name, ready, bias="0"):
    return LaneEstimate(name, 2 if ready else 1, Decimal(bias) if ready else None,
                        0, ready, (f"{name}-a",), 3)


def report(*lanes):
    return BiasReport(3, "transit", tuple(lanes))


class TestCalibrationPolicy(unittest.TestCase):
    def test_waits_when_one_lane_is_short(self):
        result = CalibrationPolicy().assess(
            report(lane("lane-1", True, "2"), lane("lane-2", False)),
            ("lane-1", "lane-2"), 3,
        )
        self.assertFalse(result.complete_ready)
        self.assertEqual(result.waiting_lanes, ("lane-2",))

    def test_complete_when_all_expected_lanes_ready(self):
        result = CalibrationPolicy().assess(
            report(lane("lane-1", True, "2"), lane("lane-2", True)),
            ("lane-1", "lane-2"), 3,
        )
        self.assertTrue(result.complete_ready)
        self.assertEqual(len(result.ready_lanes), 2)

    def test_missing_lane_remains_waiting(self):
        result = CalibrationPolicy().assess(
            report(lane("lane-1", True, "2")), ("lane-1", "lane-2"), 3,
        )
        self.assertEqual(result.waiting_lanes, ("lane-2",))

    def test_unexpected_lane_blocks_complete_scope(self):
        result = CalibrationPolicy().assess(
            report(lane("lane-1", True), lane("lane-9", True)),
            ("lane-1",), 3,
        )
        self.assertFalse(result.complete_ready)

    def test_report_version_must_match_policy(self):
        with self.assertRaises(ValueError):
            CalibrationPolicy().assess(report(lane("lane-1", True)), ("lane-1",), 4)

    def test_readiness_card_and_scope_validation(self):
        assessment = CalibrationPolicy().assess(
            report(lane("lane-1", True, "2")), ("lane-1",), 3,
        )
        self.assertEqual(readiness_card(assessment)["reason"], "all-lanes-ready")
        self.assertTrue(validate_scope(assessment, ("lane-1",)))

