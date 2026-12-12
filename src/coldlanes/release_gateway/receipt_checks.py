"""Pure preconditions used before a release claim is written."""
from hashlib import sha256


def _field(certificate, name):
    return certificate.get(name) if isinstance(certificate, dict) else getattr(certificate, name)


def claim_id_for(certificate_id: str, lane_id: str) -> str:
    material = f"{certificate_id}:{lane_id}".encode("utf-8")
    return "cl-" + sha256(material).hexdigest()[:20]


def certificate_errors(certificate, lane_id, current_rule_version) -> tuple[str, ...]:
    errors = []
    if certificate is None:
        errors.append("unknown-certificate")
        return tuple(errors)
    if _field(certificate, "status") != "active":
        errors.append("inactive-certificate")
    if lane_id not in _field(certificate, "lanes"):
        errors.append("lane-not-covered")
    if _field(certificate, "rule_version") != current_rule_version:
        errors.append("rule-mismatch")
    if lane_id not in _field(certificate, "biases"):
        errors.append("missing-lane-bias")
    return tuple(errors)


def covered_bias(certificate, lane_id) -> str:
    try:
        return _field(certificate, "biases")[lane_id]
    except (AttributeError, KeyError) as error:
        raise ValueError("lane is outside certificate scope") from error

