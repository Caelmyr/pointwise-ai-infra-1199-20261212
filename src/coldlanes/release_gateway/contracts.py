"""Release request objects."""
from dataclasses import dataclass


class GatewayRejected(ValueError):
    def __init__(self, reason, message):
        super().__init__(message)
        self.reason = reason


@dataclass(frozen=True)
class ClaimRequest:
    certificate_id: str
    lane_id: str
    consignment_id: str

    @classmethod
    def parse(cls, payload):
        values = {
            name: str(payload.get(name, "")).strip()
            for name in ("certificate_id", "lane_id", "consignment_id")
        }
        if not all(values.values()):
            raise GatewayRejected("invalid-request", "certificate, lane and consignment are required")
        return cls(**values)

    def payload(self) -> dict:
        return {
            "certificate_id": self.certificate_id,
            "lane_id": self.lane_id,
            "consignment_id": self.consignment_id,
        }

    def scope_key(self) -> str:
        return f"{self.certificate_id}:{self.lane_id}"

