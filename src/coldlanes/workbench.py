"""Application service coordinating lane evidence and release."""
from decimal import Decimal
from pathlib import Path
from threading import RLock

from .calibration_policy import CalibrationPolicy
from .lane_registry import ConfigRegistry, LaneRegistry
from .pair_intake import PairIntake, PairRecord
from .paired_bias import PairedBiasService
from .release_gateway import ReleaseGateway
from .release_ledger import LedgerService, ReleaseLedger
from .release_probe import ReleaseProbe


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
        self.intake = PairIntake()
        self.bias = PairedBiasService()
        self.policy = CalibrationPolicy()
        self.ledger_service = LedgerService(self.ledger)
        self.gateway = ReleaseGateway(self.ledger)
        self.probe = ReleaseProbe()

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
        result = self.intake.normalize(payloads)
        inserted = self.ledger_service.save_intake(result)
        return {
            "inserted": inserted,
            "duplicate_count": result.duplicate_count,
            "rejected": [item.payload() for item in result.rejected],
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
        return {
            "rule": self.rules.payload(),
            "bias": bias_report.payload(),
            "release": assessment.payload(),
            "counts": self.ledger.counts(),
        }

    def release_complete(self):
        assessment = self.assess()
        return self.gateway.issue_complete(assessment)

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
        covered = {
            lane_id
            for certificate in certificates
            for lane_id in certificate.lanes
        }
        return {
            "valid": (
                (assessment.complete_ready or not certificates)
                and all(claim.rule_version == self.rules.rule_version for claim in claims)
                and set(assessment.expected_lanes) == covered
                if certificates else True
            ),
            "complete_ready": assessment.complete_ready,
            "certificate_count": len(certificates),
            "claim_count": len(claims),
            "covered_lanes": sorted(covered),
            "waiting_lanes": list(assessment.waiting_lanes),
            "counts": self.ledger.counts(),
        }

    def config_history(self):
        return [rule.payload() for rule in self.registry.history()]

