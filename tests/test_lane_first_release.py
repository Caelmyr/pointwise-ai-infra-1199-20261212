"""Lane-first strategy: maturity, binding, claim guards and persistence."""
from decimal import Decimal
from tempfile import TemporaryDirectory
import unittest

from coldlanes.demo import EARLY, SUPPLEMENT
from coldlanes.release_gateway import GatewayRejected
from coldlanes.workbench import Workbench


def lane_certificates(workbench):
    return {
        certificate["lanes"][0]: certificate
        for certificate in workbench.certificates()
        if certificate["kind"] == "lane"
    }


def attempt(workbench, certificate_id, lane_id, consignment_id="shipment"):
    try:
        return {"accepted": True, "result": workbench.claim({
            "certificate_id": certificate_id,
            "lane_id": lane_id,
            "consignment_id": consignment_id,
        })}
    except GatewayRejected as error:
        return {"accepted": False, "reason": error.reason}


class TestLaneFirstStrategy(unittest.TestCase):
    def test_strategy_is_lane_first_and_persisted(self):
        with TemporaryDirectory() as directory:
            path = f"{directory}/coldlanes.db"
            with Workbench(path) as workbench:
                self.assertEqual(workbench.strategy, "lane-first")
                workbench.ingest(EARLY)
                workbench.release()
            with Workbench(path) as reopened:
                self.assertEqual(reopened.strategy, "lane-first")
                self.assertEqual(reopened.report()["strategy"], "lane-first")

    def test_mature_lane_is_released_while_other_retained(self):
        with Workbench(":memory:") as workbench:
            workbench.ingest(EARLY)
            result = workbench.release()
            self.assertEqual([item["lanes"] for item in result["issued"]], [["lane-1"]])
            self.assertEqual(result["issued"][0]["biases"], {"lane-1": "2"})
            self.assertEqual(result["retained_lanes"], ["lane-2"])

    def test_lane1_claimable_lane2_rejected_before_supplement(self):
        with Workbench(":memory:") as workbench:
            workbench.ingest(EARLY)
            certificate = workbench.release()["issued"][0]
            lane1 = attempt(workbench, certificate["certificate_id"], "lane-1")
            self.assertTrue(lane1["accepted"])
            self.assertEqual(lane1["result"]["claim"]["bias"], "2")
            lane2 = attempt(workbench, certificate["certificate_id"], "lane-2")
            self.assertFalse(lane2["accepted"])
            self.assertEqual(lane2["reason"], "lane-not-covered")

    def test_supplement_issues_new_certificate_without_rewriting_old(self):
        with Workbench(":memory:") as workbench:
            workbench.ingest(EARLY)
            first = workbench.release()["issued"][0]
            workbench.ingest(SUPPLEMENT)
            result = workbench.release()
            self.assertEqual(
                [item["lanes"] for item in result["issued"]],
                [["lane-1"], ["lane-2"]],
            )
            self.assertEqual(result["newly_issued"], [result["issued"][1]["certificate_id"]])
            self.assertEqual(workbench.certificate(first["certificate_id"]), first)
            by_lane = lane_certificates(workbench)
            self.assertEqual(by_lane["lane-1"]["biases"], {"lane-1": "2"})
            self.assertEqual(by_lane["lane-2"]["biases"], {"lane-2": "0"})

    def test_each_lane_claims_its_own_bias(self):
        with Workbench(":memory:") as workbench:
            workbench.ingest([*EARLY, *SUPPLEMENT])
            workbench.release()
            by_lane = lane_certificates(workbench)
            one = attempt(workbench, by_lane["lane-1"]["certificate_id"], "lane-1", "s1")
            two = attempt(workbench, by_lane["lane-2"]["certificate_id"], "lane-2", "s1")
            self.assertEqual(one["result"]["claim"]["bias"], "2")
            self.assertEqual(two["result"]["claim"]["bias"], "0")

    def test_certificates_cannot_be_swapped_between_lanes(self):
        with Workbench(":memory:") as workbench:
            workbench.ingest([*EARLY, *SUPPLEMENT])
            workbench.release()
            by_lane = lane_certificates(workbench)
            swapped = attempt(
                workbench, by_lane["lane-1"]["certificate_id"], "lane-2"
            )
            self.assertFalse(swapped["accepted"])
            self.assertEqual(swapped["reason"], "lane-not-covered")

    def test_repeat_claim_and_rule_mismatch_are_rejected(self):
        with Workbench(":memory:") as workbench:
            workbench.ingest([*EARLY, *SUPPLEMENT])
            workbench.release()
            certificate = lane_certificates(workbench)["lane-2"]
            first = attempt(workbench, certificate["certificate_id"], "lane-2", "s1")
            self.assertTrue(first["accepted"])
            replay = attempt(workbench, certificate["certificate_id"], "lane-2", "s1")
            self.assertTrue(replay["accepted"])  # idempotent replay, same cargo
            again = attempt(workbench, certificate["certificate_id"], "lane-2", "s2")
            self.assertEqual(again["reason"], "already-claimed")

    def test_prepare_does_not_issue_or_consume(self):
        with Workbench(":memory:") as workbench:
            workbench.ingest(EARLY)
            before = workbench.report()["counts"]["release_certificates"]
            prepared = workbench.prepare_release()
            self.assertEqual(prepared["action"], "ready")
            self.assertFalse(prepared["certificate_issued"])
            self.assertEqual(
                workbench.report()["counts"]["release_certificates"], before
            )
            self.assertEqual(workbench.claims(), [])

    def test_certificate_status_and_evidence_bound(self):
        with Workbench(":memory:") as workbench:
            workbench.ingest(EARLY)
            certificate = workbench.release()["issued"][0]
            self.assertEqual(certificate["rule_version"], 3)
            self.assertEqual(certificate["strategy"], "lane-first")
            self.assertEqual(
                [row["pair_id"] for row in certificate["lane_evidence"]["lane-1"]],
                ["l1-a", "l1-b", "l1-c"],
            )
            self.assertEqual(len(certificate["evidence_ids"]), 3)


class TestEvidenceConsistencyAcrossBatches(unittest.TestCase):
    def test_replay_across_batches_counts_once(self):
        with Workbench(":memory:") as workbench:
            workbench.ingest([EARLY[0]])
            result = workbench.ingest([EARLY[0]])
            self.assertEqual(result["inserted"], 0)
            self.assertEqual(result["duplicate_count"], 1)
            self.assertEqual(workbench.report()["bias"]["lanes"][0]["pair_count"], 1)

    def test_same_revision_conflict_across_batches_is_isolated(self):
        with Workbench(":memory:") as workbench:
            workbench.ingest([EARLY[0]])
            conflict = dict(EARLY[0], logger_c="1")
            result = workbench.ingest([conflict])
            self.assertEqual(result["conflicts"], ["l1-a"])
            self.assertEqual(result["rejected"][0]["reason"], "revision-conflict")
            self.assertEqual(
                workbench.ledger.pair_rows()[0]["logger_c"], "3"
            )

    def test_late_old_revision_cannot_override_newer(self):
        with Workbench(":memory:") as workbench:
            workbench.ingest([dict(EARLY[0], revision=2, logger_c="1")])
            result = workbench.ingest([dict(EARLY[0], revision=1)])
            self.assertEqual(result["rejected"][0]["reason"], "stale-revision")
            self.assertEqual(workbench.ledger.pair_rows()[0]["revision"], 2)

    def test_new_revision_conflict_across_batches_picks_newest(self):
        with Workbench(":memory:") as workbench:
            workbench.ingest([EARLY[0]])
            result = workbench.ingest([dict(EARLY[0], revision=3, logger_c="0")])
            self.assertEqual(result["superseded"], [{"pair_id": "l1-a", "revision": 1}])
            self.assertEqual(workbench.ledger.pair_rows()[0]["revision"], 3)

    def test_superseded_evidence_blocks_stale_certificate_claim(self):
        with Workbench(":memory:") as workbench:
            workbench.ingest(EARLY)
            certificate = workbench.release()["issued"][0]
            workbench.ingest([dict(EARLY[0], revision=2, logger_c="1")])
            stale = attempt(workbench, certificate["certificate_id"], "lane-1")
            self.assertFalse(stale["accepted"])
            self.assertEqual(stale["reason"], "evidence-superseded")

    def test_same_revision_content_conflict_blocks_claim(self):
        with Workbench(":memory:") as workbench:
            workbench.ingest([*EARLY, *SUPPLEMENT])
            workbench.release()
            certificate = lane_certificates(workbench)["lane-1"]
            # Force a conflicting row directly into the ledger to model a
            # corrupted/independent writer at the same revision.
            with workbench.ledger.connection:
                workbench.ledger.connection.execute(
                    "UPDATE paired_readings SET logger_c = '1' WHERE pair_id = 'l1-a'"
                )
            blocked = attempt(workbench, certificate["certificate_id"], "lane-1", "s9")
            self.assertFalse(blocked["accepted"])
            self.assertEqual(blocked["reason"], "evidence-conflict")

    def test_invalid_and_rule_mismatched_pairs_do_not_count(self):
        with Workbench(":memory:") as workbench:
            workbench.ingest([
                EARLY[0],
                {"pair_id": "x-masked", "lane_id": "lane-1", "reference_c": "9",
                 "logger_c": "-9", "revision": 1, "rule_version": 3,
                 "condition": "transit", "valid": False},
                {"pair_id": "x-oldrule", "lane_id": "lane-1", "reference_c": "5",
                 "logger_c": "3", "revision": 1, "rule_version": 2,
                 "condition": "transit", "valid": True},
            ])
            lane = workbench.report()["bias"]["lanes"][0]
            self.assertEqual(lane["pair_count"], 1)
            self.assertFalse(lane["ready"])

    def test_report_is_order_and_batch_independent(self):
        rows = [*EARLY, *SUPPLEMENT]
        with Workbench(":memory:") as whole:
            whole.ingest(rows)
            expected = whole.report()["bias"]
        with Workbench(":memory:") as split:
            split.ingest(list(reversed(rows)))
            self.assertEqual(split.report()["bias"], expected)


class TestReopenPersistence(unittest.TestCase):
    def test_lane_certificates_and_claims_survive_reopen(self):
        with TemporaryDirectory() as directory:
            path = f"{directory}/coldlanes.db"
            with Workbench(path) as workbench:
                workbench.ingest(EARLY)
                before = workbench.release()["issued"][0]
                workbench.claim({
                    "certificate_id": before["certificate_id"],
                    "lane_id": "lane-1",
                    "consignment_id": "shipment-1",
                })
                workbench.ingest(SUPPLEMENT)
                after = workbench.release()
                workbench.claim({
                    "certificate_id": after["issued"][1]["certificate_id"],
                    "lane_id": "lane-2",
                    "consignment_id": "shipment-2",
                })
            with Workbench(path) as reopened:
                self.assertEqual(reopened.strategy, "lane-first")
                certificates = lane_certificates(reopened)
                self.assertEqual(certificates["lane-1"], before)
                self.assertEqual(certificates["lane-1"]["biases"], {"lane-1": "2"})
                self.assertEqual(certificates["lane-2"]["biases"], {"lane-2": "0"})
                self.assertEqual(len(reopened.claims()), 2)
                self.assertTrue(reopened.audit()["valid"])
                repeated = attempt(
                    reopened, certificates["lane-2"]["certificate_id"], "lane-2", "other-consignment"
                )
                self.assertEqual(repeated["reason"], "already-claimed")

    def test_unsupported_strategy_value_is_rejected_on_reopen(self):
        from coldlanes.strategy import StrategyError
        with TemporaryDirectory() as directory:
            path = f"{directory}/coldlanes.db"
            with Workbench(path) as workbench:
                workbench.ledger.set_setting("release_strategy", "bogus")
            with self.assertRaises(StrategyError):
                Workbench(path).close()


if __name__ == "__main__":
    unittest.main()
