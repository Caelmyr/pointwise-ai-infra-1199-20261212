"""Paired-bias use cases."""
from coldlanes.pair_intake import PairRecord

from .estimator import compare_reports, estimate_lanes


class PairedBiasService:
    def report(self, records, rule_version, condition="transit", min_pairs=2):
        selected = tuple(records)
        if selected and not isinstance(selected[0], PairRecord):
            raise TypeError("records must be PairRecord values")
        return estimate_lanes(selected, rule_version, condition, min_pairs)

    def compare(self, records, rule_version, transform, min_pairs=2):
        original = self.report(records, rule_version, "transit", min_pairs)
        transformed = tuple(transform(record) for record in records)
        replay = self.report(transformed, rule_version, "transit", min_pairs)
        return compare_reports(original, replay)

