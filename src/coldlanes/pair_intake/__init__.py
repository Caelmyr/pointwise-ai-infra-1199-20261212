"""Public intake facade."""
from .contracts import IntakeResult, PairRecord, RejectedPair
from .normalizer import normalize_pairs
from .service import PairIntake

__all__ = ["IntakeResult", "PairRecord", "RejectedPair", "normalize_pairs", "PairIntake"]

