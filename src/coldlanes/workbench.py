"""Application service coordinating lane evidence and release."""
from decimal import Decimal
from pathlib import Path
from threading import RLock

from .calibration_policy import CalibrationPolicy
from .lane_registry import ConfigRegistry, LaneRegistry
from .pair_intake import PairIntake, PairRecord
from .paired_bias import PairedBiasService
from .release_gateway import ReleaseGateway
from .release_gateway.service import bound_evidence_errors
from .release_ledger import LedgerService, ReleaseLedger
from .release_probe import ReleaseProbe
from .strategy import DEFAULT_STRATEGY, validate_strategy


class Workbench:
    def __init__(self, database=":memory:"):
        self.database = str(database)
        self.lock = RLock()
        if self.database != ":memory:":
            Path(self.database).parent.mkdir(parents=True, exist_ok=True)
        self.config_store = ConfigRegistry(self.database)
        self.ledger = ReleaseLedger(self.database)
        self.registry = LaneRegistry(self.config_store)
        self.rules = self.registry.current()
        self.strategy = self._load_strategy()
        self.intake = PairIntake()
        self.bias = PairedBiasService()
        self.policy = CalibrationPolicy()
        self.ledger_service = LedgerService(self.ledger)
        self.gateway = ReleaseGateway(self.ledger)
        self.probe = ReleaseProbe()

    def _load_strategy(self) -> str:
        stored = self.ledger.setting("release_strategy")
        if stored is None:
            self.ledger.set_setting("release_strategy", DEFAULT_STRATEGY)
            return DEFAULT_STRATEGY
        return validate_strategy(stored)

    def close(self):
        self.ledger.close()
        self.config_store.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def configure(self, rule_version, min_pairs, lanes, condition="transit"):
        self.rules = self.registry.configure(
            rule_version, min_pairs, lanes, condition
        )
        return {
            "rule": self.rules.payload(),
            "history": [rule.payload() for rule in self.registry.history()],
        }

    def ingest(self, payloads):
        if not isinstance(payloads, list):
            raise ValueError("pairs must be a list")
        # Normalise incoming evidence together with what is already persisted so
        # that revision dedup, supersede and conflict isolation hold across
        # batches and arrival orders, not merely within one request.
        persisted = [record.payload() for record in self.records()]
        result = self.intake.normalize([*persisted, *payloads])
        existing = {row["pair_id"]: row for row in self.ledger.pair_rows()}
        new_ids = {
            record.pair_id for record in result.records
            if record.pair_id not in existing
        }
        conflict_ids = {
            item.pair_id for item in result.rejected
            if item.reason == "revision-conflict"
        }
        self.ledger.save_pairs(result.records)
        return {
            "inserted": len(new_ids),
            "stored": len(result.records),
            "duplicate_count": result.duplicate_count,
            "rejected": [item.payload() for item in result.rejected],
            "conflicts": sorted(conflict_ids),
            "superseded": [
                {"pair_id": pair_id, "revision": revision}
                for pair_id, revision in result.superseded
            ],
        }

    def records(self) -> tuple[PairRecord, ...]:
        values = []
        for row in self.ledger.pair_rows():
            values.append(PairRecord(
                pair_id=row["pair_id"],
                lane_id=row["lane_id"],
                reference_c=None if row["reference_c"] is None else Decimal(row["reference_c"]),
                logger_c=None if row["logger_c"] is None else Decimal(row["logger_c"]),
                revision=row["revision"],
                rule_version=row["rule_version"],
                condition=row["condition"],
                valid=bool(row["valid"]),
            ))
        return tuple(values)

    def calculate(self):
        return self.bias.report(
            self.records(),
            self.rules.rule_version,
            self.rules.condition,
            self.rules.min_pairs,
        )

    def assess(self):
        return self.policy.assess(
            self.calculate(),
            self.rules.lane_ids(),
            self.rules.rule_version,
        )

    def report(self):
        bias_report = self.calculate()
        assessment = self.policy.assess(
            bias_report,
            self.rules.lane_ids(),
            self.rules.rule_version,
        )
        self.ledger_service.save_report(bias_report)
        released = self._release_scope(assessment)
        released_set = set(released)
        issued_lanes = {
            lane_id
            for certificate in self.ledger.certificates()
            if certificate.kind == "lane" and certificate.status == "active"
            for lane_id in certificate.lanes
        }
        claimed_lanes = {claim.lane_id for claim in self.ledger.claims()}
        return {
            "rule": self.rules.payload(),
            "strategy": self.strategy,
            "bias": bias_report.payload(),
            "release": assessment.payload(),
            "summary": {
                "strategy": self.strategy,
                "mature_lanes": sorted(released_set),
                "retained_lanes": sorted(
                    set(assessment.expected_lanes) - released_set
                ),
                "issued_lanes": sorted(issued_lanes),
                "claimed_lanes": sorted(claimed_lanes),
                "complete_ready": assessment.complete_ready,
            },
            "lanes": [
                {
                    "lane_id": lane_id,
                    "ready": lane_id in {item.lane_id for item in assessment.ready_lanes},
                    "releasable": lane_id in released_set,
                    "certificate_issued": lane_id in issued_lanes,
                    "claimed": lane_id in claimed_lanes,
                }
                for lane_id in assessment.expected_lanes
            ],
            "counts": self.ledger.counts(),
        }

    def release_complete(self):
        assessment = self.assess()
        return self.gateway.issue_complete(assessment)

    # -- persisted lane-first strategy ---------------------------------
    def _release_scope(self, assessment):
        """Which lanes the persisted strategy would release right now."""
        if self.strategy == "lane-first":
            return tuple(lane.lane_id for lane in assessment.ready_lanes)
        return assessment.expected_lanes if assessment.complete_ready else ()

    def prepare_release(self):
        """Preview the formal action.  Never writes a certificate or claim."""
        assessment = self.assess()
        result = self.gateway.prepare_lanes(assessment, self.strategy)
        result["rule_version"] = assessment.rule_version
        return result

    def release_lanes(self):
        """Formal lane-first action: issue a certificate per mature lane."""
        assessment = self.assess()
        result = self.gateway.issue_lanes(assessment, self.strategy)
        result["rule_version"] = assessment.rule_version
        return result

    def release(self):
        """The single formal release action for the persisted strategy."""
        return self.release_lanes()

    def claim(self, payload):
        return self.gateway.claim(payload, self.rules.rule_version)

    def certificate(self, certificate_id):
        return self.gateway.certificate(certificate_id)

    def certificates(self):
        return [certificate.payload() for certificate in self.ledger.certificates()]

    def claims(self):
        return [claim.payload() for claim in self.ledger.claims()]

    def snapshot(self):
        return {
            "rule": self.rules.payload(),
            "ledger": self.ledger_service.snapshot(),
            "pairs": list(self.ledger.pair_rows()),
        }

    def invariants(self, rounds=12, seed=17):
        return self.probe.inspect(self.records(), rounds, seed).payload()

    def audit(self):
        bias_report = self.calculate()
        assessment = self.policy.assess(
            bias_report,
            self.rules.lane_ids(),
            self.rules.rule_version,
        )
        certificates = self.ledger.certificates()
        claims = self.ledger.claims()
        expected = set(assessment.expected_lanes)
        covered = {lane_id for certificate in certificates for lane_id in certificate.lanes}
        bound_ok = all(
            not bound_evidence_errors(self.ledger, certificate, lane_id)
            for certificate in certificates
            for lane_id in certificate.lanes
        )
        by_id = {certificate.certificate_id: certificate for certificate in certificates}
        claims_ok = all(
            claim.rule_version == self.rules.rule_version
            and claim.certificate_id in by_id
            and claim.lane_id in by_id[claim.certificate_id].lanes
            and claim.lane_id in expected
            and claim.bias == by_id[claim.certificate_id].biases.get(claim.lane_id)
            for claim in claims
        )
        return {
            "valid": bound_ok and claims_ok and covered <= expected,
            "strategy": self.strategy,
            "complete_ready": assessment.complete_ready,
            "certificate_count": len(certificates),
            "claim_count": len(claims),
            "covered_lanes": sorted(covered),
            "waiting_lanes": list(assessment.waiting_lanes),
            "counts": self.ledger.counts(),
        }

    def config_history(self):
        return [rule.payload() for rule in self.registry.history()]

