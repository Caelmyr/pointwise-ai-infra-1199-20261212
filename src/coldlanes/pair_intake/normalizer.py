"""Validation, revision selection and deterministic pairing intake."""
from decimal import Decimal, InvalidOperation
from collections.abc import Iterable, Mapping

from .contracts import (
    IntakeResult,
    PairRecord,
    PairValidationError,
    RejectedPair,
    require_mapping,
)


MISSING = {"", "-", "n/a", "null", "none", "unknown", "未知"}


def _text(payload: Mapping, name: str, default=None):
    value = payload.get(name, default)
    if value is None:
        if default is None:
            raise PairValidationError(f"{name} is required")
        return default
    text = str(value).strip()
    if not text:
        raise PairValidationError(f"{name} is required")
    return text


def _integer(payload: Mapping, name: str) -> int:
    try:
        value = int(payload[name])
    except (KeyError, TypeError, ValueError) as error:
        raise PairValidationError(f"{name} must be an integer") from error
    if value < 1:
        raise PairValidationError(f"{name} must be positive")
    return value


def _decimal(value, name: str, required: bool) -> Decimal | None:
    if value is None:
        if required:
            raise PairValidationError(f"{name} is missing")
        return None
    text = str(value).strip()
    if text.lower() in MISSING:
        if required:
            raise PairValidationError(f"{name} is missing")
        return None
    try:
        result = Decimal(text)
    except InvalidOperation as error:
        raise PairValidationError(f"{name} is not decimal") from error
    if not result.is_finite():
        raise PairValidationError(f"{name} must be finite")
    return result


def parse_pair(payload: Mapping) -> PairRecord:
    require_mapping(payload)
    valid_value = payload.get("valid", True)
    if isinstance(valid_value, str):
        valid = valid_value.strip().lower() not in {"false", "0", "no", "masked"}
    else:
        valid = bool(valid_value)
    return PairRecord(
        pair_id=_text(payload, "pair_id"),
        lane_id=_text(payload, "lane_id"),
        reference_c=_decimal(payload.get("reference_c"), "reference_c", valid),
        logger_c=_decimal(payload.get("logger_c"), "logger_c", valid),
        revision=_integer(payload, "revision"),
        rule_version=_integer(payload, "rule_version"),
        condition=_text(payload, "condition", "transit"),
        valid=valid,
    )


def normalize_pairs(payloads: Iterable[Mapping | PairRecord]) -> IntakeResult:
    selected: dict[str, PairRecord] = {}
    rejected: list[RejectedPair] = []
    superseded: list[tuple[str, int]] = []
    duplicates = 0
    for raw in payloads:
        try:
            record = raw if isinstance(raw, PairRecord) else parse_pair(raw)
        except PairValidationError as error:
            pair_id = str(raw.get("pair_id", "unknown")) if isinstance(raw, Mapping) else "unknown"
            revision = raw.get("revision") if isinstance(raw, Mapping) else None
            rejected.append(RejectedPair(pair_id, str(error), revision))
            continue
        current = selected.get(record.pair_id)
        if current is None:
            selected[record.pair_id] = record
            continue
        if record.revision > current.revision:
            superseded.append((current.pair_id, current.revision))
            selected[record.pair_id] = record
        elif record.revision < current.revision:
            rejected.append(RejectedPair(record.pair_id, "stale-revision", record.revision))
        elif record.fingerprint() == current.fingerprint():
            duplicates += 1
        else:
            rejected.append(RejectedPair(record.pair_id, "revision-conflict", record.revision))
    return IntakeResult(
        records=tuple(selected[key] for key in sorted(selected)),
        rejected=tuple(sorted(rejected, key=lambda item: (item.reason, item.pair_id, item.revision or 0))),
        duplicate_count=duplicates,
        superseded=tuple(sorted(superseded)),
    )

