"""Invariant checking use cases."""
from .contracts import ProbeResult
from .replay import fuzz_replays, replay_digest, shifted_equal


class ReleaseProbe:
    def inspect(self, records, rounds=12, seed=17):
        records = tuple(records)
        shift_ok = shifted_equal(records)
        replay_ok = fuzz_replays(records, rounds, seed)
        return ProbeResult(
            stable=shift_ok and replay_ok,
            samples=len(records),
            digest=replay_digest(records),
            checks={
                "equal_shift": shift_ok,
                "reorder_replay": replay_ok,
            },
        )

