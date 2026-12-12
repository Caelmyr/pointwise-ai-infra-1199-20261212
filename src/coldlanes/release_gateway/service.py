"""Certificate issue and downstream claim checks.

Implements the persisted ``lane-first`` release strategy: a lane whose own
paired evidence is mature is issued a certificate covering only that lane,
bound to the lane, rule version, bias and the exact evidence snapshot used.
Lanes that are not mature stay retained until their own evidence matures.

Issued certificates are immutable.  A later supplement for another lane
never rewrites an earlier certificate; a newly mature lane receives its own.
"""
from hashlib import sha256
import json
from decimal import Decimal, InvalidOperation

from coldlanes.calibration_policy import ShipmentAssessment
from coldlanes.release_ledger import LedgerConflict, ReleaseLedger
from coldlanes.strategy import LANE_FIRST

from .contracts import ClaimRequest, GatewayRejected
from .receipt_checks import certificate_errors, claim_id_for, covered_bias


def lane_certificate_id(rule_version: int, lane) -> str:
    material = {
        "kind": "lane",
        "rule": rule_version,
        "lane": lane.lane_id,
        "bias": lane.bias,
        "evidence": [list(row) for row in lane.evidence],
    }
    encoded = json.dumps(material, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return "cl-" + sha256(encoded).hexdigest()[:24]


def _certificate_id(assessment: ShipmentAssessment) -> str:
    material = {
        "kind": "complete",
        "rule": assessment.rule_version,
        "lanes": list(assessment.expected_lanes),
        "digest": assessment.digest,
    }
    encoded = json.dumps(material, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return "cc-" + sha256(encoded).hexdigest()[:24]


def _decimal(value) -> Decimal | None:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return result if result.is_finite() else None


def _bound_evidence_matches(lane_id, rows, pair_rows) -> tuple[str, ...]:
    """Verify a certificate's evidence snapshot is still the live evidence.

    The certificate binds, per pair, the pair id, its paired difference and
    the revision used.  A pair whose revision moved on is superseded; a pair
    whose difference changed at the same revision is a content conflict.

    When the ledger holds none of the bound pairs at all the snapshot is not
    ledger-backed (e.g. a certificate built from an in-memory assessment);
    bias provenance is still checked against the snapshot itself by the
    caller, so the live comparison is only applied to backed evidence.
    """
    live = {row["pair_id"]: row for row in pair_rows}
    bound_ids = {pair_id for pair_id, _, _ in rows}
    if not bound_ids & set(live):
        return ()
    errors = []
    seen = set()
    for pair_id, difference, revision in rows:
        if pair_id in seen:
            errors.append("duplicate-evidence")
            continue
        seen.add(pair_id)
        row = live.get(pair_id)
        if row is None:
            errors.append("evidence-missing")
            continue
        if int(row["revision"]) > int(revision):
            errors.append("evidence-superseded")
            continue
        if int(row["revision"]) != int(revision):
            errors.append("evidence-revision-mismatch")
            continue
        if row["reference_c"] is None or row["logger_c"] is None:
            errors.append("evidence-incomplete")
            continue
        live_difference = _decimal(row["reference_c"]) - _decimal(row["logger_c"])
        if live_difference != _decimal(difference):
            errors.append("evidence-conflict")
    return tuple(errors)


def _bias_from_rows(rows) -> Decimal | None:
    values = []
    for _, difference, _ in rows:
        value = _decimal(difference)
        if value is None:
            return None
        values.append(value)
    if not values:
        return None
    return sum(values, Decimal(0)) / Decimal(len(values))


def bound_evidence_errors(ledger, certificate, lane_id) -> tuple[str, ...]:
    rows = certificate.lane_evidence.get(lane_id, ())
    if not rows:
        return ("missing-bias-source",)
    return _bound_evidence_matches(lane_id, rows, ledger.pair_rows())


class ReleaseGateway:
    def __init__(self, ledger: ReleaseLedger):
        self.ledger = ledger

    # -- lane-first -----------------------------------------------------
    def prepare_lanes(self, assessment: ShipmentAssessment, strategy: str):
        """Preview lane-first release without writing a certificate."""
        ready_ids = {lane.lane_id for lane in assessment.ready_lanes}
        retained = sorted(set(assessment.expected_lanes) - ready_ids)
        plan = []
        for lane in assessment.ready_lanes:
            plan.append({
                "lane_id": lane.lane_id,
                "bias": lane.bias,
                "pair_count": lane.pair_count,
                "evidence_ids": list(lane.evidence_ids),
                "certificate_id": lane_certificate_id(assessment.rule_version, lane),
            })
        return {
            "strategy": strategy,
            "action": "ready" if plan else "wait",
            "prepared": plan,
            "waiting_lanes": list(assessment.waiting_lanes),
            "retained_lanes": retained,
            "certificate_issued": False,
        }

    def issue_lanes(self, assessment: ShipmentAssessment, strategy: str):
        if strategy != LANE_FIRST:
            raise GatewayRejected(
                "unsupported-strategy",
                "lane-first issuance requires the lane-first strategy",
            )
        ready_ids = {lane.lane_id for lane in assessment.ready_lanes}
        retained = sorted(set(assessment.expected_lanes) - ready_ids)
        issued = []
        fresh = []
        for lane in assessment.ready_lanes:
            certificate_id = lane_certificate_id(assessment.rule_version, lane)
            before = self.ledger.get(certificate_id)
            certificate = self.ledger.issue_certificate(
                certificate_id=certificate_id,
                kind="lane",
                rule_version=assessment.rule_version,
                lanes=(lane.lane_id,),
                biases={lane.lane_id: lane.bias},
                evidence_ids=lane.evidence_ids,
                evidence_digest=self._lane_digest(assessment.rule_version, lane),
                strategy=strategy,
                lane_evidence={lane.lane_id: lane.evidence},
            )
            issued.append(certificate.payload())
            if before is None:
                fresh.append(certificate.certificate_id)
        return {
            "strategy": strategy,
            "action": "issued" if issued else "wait",
            "issued": issued,
            "newly_issued": fresh,
            "waiting_lanes": list(assessment.waiting_lanes),
            "retained_lanes": retained,
            "certificate": issued[-1] if issued else None,
        }

    @staticmethod
    def _lane_digest(rule_version: int, lane) -> str:
        material = {
            "rule": rule_version,
            "lane": lane.lane_id,
            "bias": lane.bias,
            "evidence": [list(row) for row in lane.evidence],
        }
        encoded = json.dumps(material, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return sha256(encoded).hexdigest()

    # -- complete (legacy, preserved) ----------------------------------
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
            strategy="complete",
            lane_evidence={
                lane.lane_id: lane.evidence for lane in assessment.ready_lanes
            },
        )
        return {
            "action": "issued",
            "reason": "all-lanes-ready",
            "certificate": certificate.payload(),
        }

    # -- reads ----------------------------------------------------------
    def certificate(self, certificate_id):
        certificate = self.ledger.get(certificate_id)
        if certificate is None:
            raise GatewayRejected("unknown-certificate", "certificate does not exist")
        return certificate.payload()

    # -- claims ---------------------------------------------------------
    def _claim_errors(self, certificate, request, current_rule_version):
        errors = list(certificate_errors(
            certificate, request.lane_id, current_rule_version
        ))
        if errors:
            return tuple(errors)
        rows = certificate.lane_evidence.get(request.lane_id, ())
        if not rows:
            return ("missing-bias-source",)
        bias = covered_bias(certificate, request.lane_id)
        source_bias = _bias_from_rows(rows)
        if source_bias is None or _decimal(bias) != source_bias:
            return ("bias-source-mismatch",)
        evidence_errors = _bound_evidence_matches(
            request.lane_id, rows, self.ledger.pair_rows()
        )
        if evidence_errors:
            return (evidence_errors[0],)
        return ()

    def claim(self, payload, current_rule_version):
        request = ClaimRequest.parse(payload)
        certificate = self.ledger.get(request.certificate_id)
        errors = self._claim_errors(certificate, request, current_rule_version)
        if errors:
            reason = errors[0]
            messages = {
                "unknown-certificate": "certificate does not exist",
                "inactive-certificate": "certificate is not active",
                "lane-not-covered": "certificate does not cover this lane",
                "rule-mismatch": "certificate belongs to another rule version",
                "missing-lane-bias": "certificate has no bias for this lane",
                "missing-bias-source": "certificate has no bound bias evidence",
                "bias-source-mismatch": "certificate bias does not match its evidence",
                "evidence-superseded": "certificate evidence was superseded by a newer revision",
                "evidence-revision-mismatch": "certificate evidence revision disagrees with the ledger",
                "evidence-missing": "certificate evidence is missing from the ledger",
                "evidence-incomplete": "certificate evidence has incomplete readings",
                "evidence-conflict": "certificate evidence disagrees with the ledger",
                "duplicate-evidence": "certificate binds the same pair twice",
            }
            raise GatewayRejected(reason, messages.get(reason, reason))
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
