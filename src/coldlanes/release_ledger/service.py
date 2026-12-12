"""Ledger application service."""
from .contracts import LedgerConflict


class LedgerService:
    def __init__(self, repository):
        self.repository = repository

    def save_intake(self, result):
        return self.repository.save_pairs(result.records)

    def save_report(self, report):
        self.repository.save_report(report)

    def certificate(self, certificate_id):
        return self.repository.get(certificate_id)

    def claims(self):
        return self.repository.claims()

    def snapshot(self):
        return {
            "counts": self.repository.counts(),
            "certificates": [item.payload() for item in self.repository.certificates()],
            "claims": [item.payload() for item in self.repository.claims()],
        }

    def conflict(self, message):
        raise LedgerConflict(message)

