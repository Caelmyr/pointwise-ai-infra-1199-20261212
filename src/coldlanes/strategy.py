"""Persisted release-strategy selection.

This deployment implements the lane-first strategy: each lane becomes
claimable as soon as its own paired evidence is mature.  The strategy name
is stored in SQLite so reports, formal release actions, claims and reopened
processes all agree on the same behaviour.
"""

LANE_FIRST = "lane-first"

SUPPORTED_STRATEGIES = (LANE_FIRST,)

DEFAULT_STRATEGY = LANE_FIRST


class StrategyError(ValueError):
    """Raised when a release strategy is not implemented by this service."""


def validate_strategy(value) -> str:
    text = str(value).strip()
    if text not in SUPPORTED_STRATEGIES:
        raise StrategyError(
            "unsupported release strategy; this deployment implements "
            + ", ".join(SUPPORTED_STRATEGIES)
        )
    return text
