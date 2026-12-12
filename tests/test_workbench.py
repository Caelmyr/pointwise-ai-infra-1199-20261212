from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from http.server import ThreadingHTTPServer
from urllib.request import urlopen
import json

from coldlanes.demo import EARLY, SUPPLEMENT, baseline_contract, sample
from coldlanes.http_api import handler_for
from coldlanes.workbench import Workbench


class TestWorkbench(unittest.TestCase):
    def test_demo_waits_then_issues_complete_certificate(self):
        with Workbench(":memory:") as workbench:
            result = sample(workbench)
            self.assertEqual(result["waiting"]["action"], "wait")
            self.assertEqual(result["issued"]["action"], "issued")
            self.assertTrue(result["claim"]["accepted"])

    def test_baseline_complete_contract(self):
        result = baseline_contract()
        self.assertEqual(result["issued"]["certificate"]["kind"], "complete")
        self.assertEqual(result["issued"]["certificate"]["biases"]["lane-1"], "2")

    def test_report_contains_both_lane_biases_after_supplement(self):
        with Workbench(":memory:") as workbench:
            workbench.ingest([*EARLY, *SUPPLEMENT])
            report = workbench.report()
            self.assertTrue(report["release"]["complete_ready"])
            self.assertEqual(
                [lane["bias"] for lane in report["bias"]["lanes"]],
                ["2", "0"],
            )

    def test_certificate_and_claim_survive_reopen(self):
        with TemporaryDirectory() as directory:
            path = f"{directory}/coldlanes.db"
            with Workbench(path) as workbench:
                workbench.ingest([*EARLY, *SUPPLEMENT])
                certificate = workbench.release_complete()["certificate"]
                workbench.claim({
                    "certificate_id": certificate["certificate_id"],
                    "lane_id": "lane-1",
                    "consignment_id": "shipment-7",
                })
            with Workbench(path) as reopened:
                self.assertEqual(len(reopened.certificates()), 1)
                self.assertEqual(len(reopened.claims()), 1)
                self.assertTrue(reopened.audit()["valid"])

    def test_invariants_are_exposed(self):
        with Workbench(":memory:") as workbench:
            workbench.ingest(EARLY)
            result = workbench.invariants(rounds=3)
            self.assertTrue(result["checks"]["equal_shift"])
            self.assertTrue(result["checks"]["reorder_replay"])

    def test_http_report_uses_workbench_from_handler_thread(self):
        workbench = Workbench(":memory:")
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(workbench))
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with urlopen(f"http://127.0.0.1:{server.server_port}/v1/report") as response:
                payload = json.load(response)
            self.assertEqual(payload["rule"]["rule_version"], 3)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=1)
            workbench.close()

