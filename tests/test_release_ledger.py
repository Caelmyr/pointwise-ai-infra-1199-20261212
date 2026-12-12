from decimal import Decimal
import unittest

from coldlanes.pair_intake import PairRecord, normalize_pairs
from coldlanes.paired_bias import estimate_lanes
from coldlanes.release_ledger import LedgerConflict, ReleaseLedger


def record(pair_id, value, revision=1):
    return PairRecord(
        pair_id, "lane-1", Decimal(value), Decimal("0"),
        revision, 3, "transit", True,
    )


class TestReleaseLedger(unittest.TestCase):
    def setUp(self):
        self.ledger = ReleaseLedger()
        self.addCleanup(self.ledger.close)

    def test_pair_revision_replaces_existing(self):
        self.ledger.save_pairs((record("a", "2"),))
        self.ledger.save_pairs((record("a", "3", 2),))
        self.assertEqual(self.ledger.pair_rows()[0]["revision"], 2)

    def test_report_snapshot_is_saved(self):
        rows = (record("a", "2"), record("b", "2"))
        self.ledger.save_report(estimate_lanes(rows, 3, "transit"))
        self.assertEqual(self.ledger.counts()["lane_calibrations"], 1)

    def test_certificate_issue_is_idempotent(self):
        first = self.ledger.issue_certificate(
            "cc-1", "complete", 3, ("lane-1",), {"lane-1": "2"},
            ("a", "b"), "digest",
        )
        second = self.ledger.issue_certificate(
            "cc-1", "complete", 3, ("lane-1",), {"lane-1": "2"},
            ("a", "b"), "digest",
        )
        self.assertEqual(first.payload(), second.payload())

    def test_certificate_identity_collision_is_rejected(self):
        self.ledger.issue_certificate(
            "cc-1", "complete", 3, ("lane-1",), {"lane-1": "2"},
            ("a",), "digest",
        )
        with self.assertRaises(LedgerConflict):
            self.ledger.issue_certificate(
                "cc-1", "complete", 3, ("lane-1",), {"lane-1": "3"},
                ("a",), "digest",
            )

    def test_same_claim_replay_is_idempotent(self):
        self.ledger.issue_certificate(
            "cc-1", "complete", 3, ("lane-1",), {"lane-1": "2"},
            ("a",), "digest",
        )
        first = self.ledger.add_claim("cc-1", "lane-1", "cargo-1", 3, "2", "cl-1")
        second = self.ledger.add_claim("cc-1", "lane-1", "cargo-1", 3, "2", "cl-1")
        self.assertEqual(first.payload(), second.payload())

    def test_certificate_lane_cannot_change_consignment(self):
        self.ledger.issue_certificate(
            "cc-1", "complete", 3, ("lane-1",), {"lane-1": "2"},
            ("a",), "digest",
        )
        self.ledger.add_claim("cc-1", "lane-1", "cargo-1", 3, "2", "cl-1")
        with self.assertRaises(LedgerConflict):
            self.ledger.add_claim("cc-1", "lane-1", "cargo-2", 3, "2", "cl-2")

    def test_counts_reflect_persisted_rows(self):
        self.ledger.save_pairs(normalize_pairs([record("a", "2").payload()]).records)
        self.assertEqual(self.ledger.counts()["paired_readings"], 1)

