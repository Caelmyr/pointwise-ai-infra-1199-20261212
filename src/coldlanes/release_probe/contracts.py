"""Probe result value object."""
from dataclasses import dataclass


@dataclass(frozen=True)
class ProbeResult:
    stable: bool
    samples: int
    digest: str
    checks: dict

    def payload(self) -> dict:
        return {
            "stable": self.stable,
            "samples": self.samples,
            "digest": self.digest,
            "checks": dict(self.checks),
        }

