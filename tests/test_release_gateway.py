import unittest

from coldlanes.calibration_policy import CalibrationPolicy
from coldlanes.paired_bias import estimate_lanes
from coldlanes.pair_intake import PairRecord
from coldlanes.release_gateway import GatewayRejected, ReleaseGateway, certificate_errors, claim_id_for
from coldlanes.release_ledger import ReleaseLedger


def record(pair_id, lane, difference):
    return PairRecord(
        pair_id, lane, difference, 0, 1, 3, "transit", True,
    )


def assessment(full=True):
    rows = [
        record("a", "lane-1", 2),
        record("b", "lane-1", 2),
        record("c", "lane-2", 0),
    ]
    if full:
        rows.append(record("d", "lane-2", 0))
    report = estimate_lanes(tuple(rows), 3, "transit", 2)
    return CalibrationPolicy().assess(report, ("lane-1", "lane-2"), 3)


class TestReleaseGateway(unittest.TestCase):
    def setUp(self):
        self.ledger = ReleaseLedger()
        self.addCleanup(self.ledger.close)
        self.gateway = ReleaseGateway(self.ledger)

    def test_incomplete_shipment_has_no_certificate(self):
        result = self.gateway.issue_complete(assessment(False))
        self.assertEqual(result["action"], "wait")
        self.assertIsNone(result["certificate"])

    def test_complete_shipment_issues_one_certificate(self):
        first = self.gateway.issue_complete(assessment())
        second = self.gateway.issue_complete(assessment())
        self.assertEqual(first["certificate"]["certificate_id"], second["certificate"]["certificate_id"])
        self.assertEqual(first["certificate"]["lanes"], ["lane-1", "lane-2"])

    def test_claim_target_lane_uses_certificate_bias(self):
        certificate = self.gateway.issue_complete(assessment())["certificate"]
        result = self.gateway.claim({
            "certificate_id": certificate["certificate_id"],
            "lane_id": "lane-2",
            "consignment_id": "shipment-1",
        }, 3)
        self.assertEqual(result["claim"]["bias"], "0")

    def test_unknown_lane_is_rejected(self):
        certificate = self.gateway.issue_complete(assessment())["certificate"]
        with self.assertRaises(GatewayRejected) as raised:
            self.gateway.claim({
                "certificate_id": certificate["certificate_id"],
                "lane_id": "lane-9",
                "consignment_id": "shipment-1",
            }, 3)
        self.assertEqual(raised.exception.reason, "lane-not-covered")

    def test_claim_replay_is_idempotent(self):
        certificate = self.gateway.issue_complete(assessment())["certificate"]
        payload = {
            "certificate_id": certificate["certificate_id"],
            "lane_id": "lane-1",
            "consignment_id": "shipment-1",
        }
        self.assertEqual(self.gateway.claim(payload, 3), self.gateway.claim(payload, 3))

    def test_certificate_rule_must_match_current_rule(self):
        certificate = self.gateway.issue_complete(assessment())["certificate"]
        with self.assertRaises(GatewayRejected) as raised:
            self.gateway.claim({
                "certificate_id": certificate["certificate_id"],
                "lane_id": "lane-1",
                "consignment_id": "shipment-1",
            }, 4)
        self.assertEqual(raised.exception.reason, "rule-mismatch")

    def test_receipt_helpers_expose_lane_scope(self):
        certificate = self.gateway.issue_complete(assessment())["certificate"]
        self.assertTrue(certificate_errors(certificate, "lane-1", 3) == ())
        self.assertTrue(claim_id_for(certificate["certificate_id"], "lane-1").startswith("cl-"))

