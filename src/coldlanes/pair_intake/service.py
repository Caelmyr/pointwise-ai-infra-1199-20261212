"""Application-level pair intake."""
from typing import Iterable

from .normalizer import normalize_pairs


class PairIntake:
    def ingest(self, payloads: Iterable) -> dict:
        return normalize_pairs(payloads).payload()

    def normalize(self, payloads: Iterable):
        return normalize_pairs(payloads)

