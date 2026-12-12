"""Calibration policy service."""
from .policy import assess_shipment


class CalibrationPolicy:
    def assess(self, report, expected_lanes, rule_version):
        return assess_shipment(report, tuple(expected_lanes), rule_version)

