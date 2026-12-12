"""Persistent release objects."""
from dataclasses import dataclass
import json


class LedgerConflict(ValueError):
    """Raised when a transaction conflicts with persisted state."""


@dataclass(frozen=True)
class ReleaseCertificate:
    certificate_id: str
    kind: str
    rule_version: int
    lanes: tuple[str, ...]
    biases: dict[str, str]
    evidence_ids: tuple[str, ...]
    evidence_digest: str
    status: str
    issued_at: str

    def payload(self) -> dict:
        return {
            "certificate_id": self.certificate_id,
            "kind": self.kind,
            "rule_version": self.rule_version,
            "lanes": list(self.lanes),
            "biases": dict(self.biases),
            "evidence_ids": list(self.evidence_ids),
            "evidence_digest": self.evidence_digest,
            "status": self.status,
            "issued_at": self.issued_at,
        }


@dataclass(frozen=True)
class Claim:
    claim_id: str
    certificate_id: str
    lane_id: str
    consignment_id: str
    rule_version: int
    bias: str
    created_at: str

    def payload(self) -> dict:
        return {
            "claim_id": self.claim_id,
            "certificate_id": self.certificate_id,
            "lane_id": self.lane_id,
            "consignment_id": self.consignment_id,
            "rule_version": self.rule_version,
            "bias": self.bias,
            "created_at": self.created_at,
        }


def encode_lanes(lanes: tuple[str, ...]) -> str:
    return json.dumps(list(lanes), separators=(",", ":"))


def encode_biases(biases: dict[str, str]) -> str:
    return json.dumps(biases, sort_keys=True, separators=(",", ":"))

