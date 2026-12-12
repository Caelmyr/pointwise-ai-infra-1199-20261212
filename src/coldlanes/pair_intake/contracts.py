"""Value objects shared by pair intake consumers."""
from dataclasses import dataclass
from decimal import Decimal
from collections.abc import Mapping


class PairValidationError(ValueError):
    """Raised when a pair cannot be represented safely."""


@dataclass(frozen=True)
class PairRecord:
    pair_id: str
    lane_id: str
    reference_c: Decimal | None
    logger_c: Decimal | None
    revision: int
    rule_version: int
    condition: str
    valid: bool

    @property
    def difference(self) -> Decimal | None:
        if not self.valid or self.reference_c is None or self.logger_c is None:
            return None
        return self.reference_c - self.logger_c

    def identity(self) -> tuple:
        return (self.pair_id, self.revision)

    def fingerprint(self) -> tuple:
        return (
            self.lane_id,
            self.reference_c,
            self.logger_c,
            self.revision,
            self.rule_version,
            self.condition,
            self.valid,
        )

    def payload(self) -> dict:
        return {
            "pair_id": self.pair_id,
            "lane_id": self.lane_id,
            "reference_c": decimal_text(self.reference_c),
            "logger_c": decimal_text(self.logger_c),
            "revision": self.revision,
            "rule_version": self.rule_version,
            "condition": self.condition,
            "valid": self.valid,
        }


@dataclass(frozen=True)
class RejectedPair:
    pair_id: str
    reason: str
    revision: int | None = None

    def payload(self) -> dict:
        value = {"pair_id": self.pair_id, "reason": self.reason}
        if self.revision is not None:
            value["revision"] = self.revision
        return value


@dataclass(frozen=True)
class IntakeResult:
    records: tuple[PairRecord, ...]
    rejected: tuple[RejectedPair, ...]
    duplicate_count: int
    superseded: tuple[tuple[str, int], ...]

    def payload(self) -> dict:
        return {
            "records": [record.payload() for record in self.records],
            "rejected": [item.payload() for item in self.rejected],
            "duplicate_count": self.duplicate_count,
            "superseded": [
                {"pair_id": pair_id, "revision": revision}
                for pair_id, revision in self.superseded
            ],
        }

    def for_rule(self, rule_version: int, condition: str | None = None) -> tuple[PairRecord, ...]:
        return tuple(
            record for record in self.records
            if record.rule_version == rule_version
            and (condition is None or record.condition == condition)
        )


def decimal_text(value: Decimal | None, places: str = "0.001") -> str | None:
    if value is None:
        return None
    quantized = value.quantize(Decimal(places))
    if quantized == 0:
        quantized = Decimal("0.000")
    text = format(quantized.normalize(), "f")
    return text if "." not in text else text.rstrip("0").rstrip(".")


def require_mapping(payload: Mapping | PairRecord) -> Mapping:
    if isinstance(payload, Mapping):
        return payload
    raise PairValidationError("pair payload must be a mapping")

