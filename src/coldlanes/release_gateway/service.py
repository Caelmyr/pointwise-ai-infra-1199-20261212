"""Certificate issue and downstream claim checks."""
from hashlib import sha256
import json

from coldlanes.calibration_policy import ShipmentAssessment
from coldlanes.release_ledger import LedgerConflict, ReleaseLedger

from .contracts import ClaimRequest, GatewayRejected
from .receipt_checks import certificate_errors, claim_id_for, covered_bias


def _certificate_id(assessment: ShipmentAssessment) -> str:
    material = {
        "kind": "complete",
        "rule": assessment.rule_version,
        "lanes": list(assessment.expected_lanes),
        "digest": assessment.digest,
    }
    encoded = json.dumps(material, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return "cc-" + sha256(encoded).hexdigest()[:24]


class ReleaseGateway:
    def __init__(self, ledger: ReleaseLedger):
        self.ledger = ledger

    def issue_complete(self, assessment: ShipmentAssessment):
        if not assessment.complete_ready:
            return {
                "action": "wait",
                "reason": "incomplete-lane-evidence",
                "waiting_lanes": list(assessment.waiting_lanes),
                "certificate": None,
            }
        biases = {lane.lane_id: lane.bias for lane in assessment.ready_lanes}
        evidence = tuple(
            evidence_id
            for lane in assessment.ready_lanes
            for evidence_id in lane.evidence_ids
        )
        certificate = self.ledger.issue_certificate(
            certificate_id=_certificate_id(assessment),
            kind="complete",
            rule_version=assessment.rule_version,
            lanes=assessment.expected_lanes,
            biases=biases,
            evidence_ids=evidence,
            evidence_digest=assessment.digest,
        )
        return {
            "action": "issued",
            "reason": "all-lanes-ready",
            "certificate": certificate.payload(),
        }

    def certificate(self, certificate_id):
        certificate = self.ledger.get(certificate_id)
        if certificate is None:
            raise GatewayRejected("unknown-certificate", "certificate does not exist")
        return certificate.payload()

    def claim(self, payload, current_rule_version):
        request = ClaimRequest.parse(payload)
        certificate = self.ledger.get(request.certificate_id)
        errors = certificate_errors(certificate, request.lane_id, current_rule_version)
        if errors:
            reason = errors[0]
            messages = {
                "unknown-certificate": "certificate does not exist",
                "inactive-certificate": "certificate is not active",
                "lane-not-covered": "certificate does not cover this lane",
                "rule-mismatch": "certificate belongs to another rule version",
                "missing-lane-bias": "certificate has no bias for this lane",
            }
            raise GatewayRejected(reason, messages[reason])
        claim_id = claim_id_for(request.certificate_id, request.lane_id)
        try:
            claim = self.ledger.add_claim(
                certificate_id=request.certificate_id,
                lane_id=request.lane_id,
                consignment_id=request.consignment_id,
                rule_version=certificate.rule_version,
                bias=covered_bias(certificate, request.lane_id),
                claim_id=claim_id,
            )
        except LedgerConflict as error:
            raise GatewayRejected("already-claimed", str(error)) from error
        return {
            "accepted": True,
            "claim": claim.payload(),
            "certificate": certificate.payload(),
        }

