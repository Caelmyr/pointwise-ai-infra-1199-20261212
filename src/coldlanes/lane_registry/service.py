"""Configuration use cases."""
from .contracts import LaneConfig, RuleConfig


class LaneRegistry:
    def __init__(self, repository):
        self.repository = repository

    def current(self):
        return self.repository.bootstrap()

    def configure(self, rule_version, min_pairs, lanes, condition="transit"):
        existing = self.repository.current()
        lane_values = tuple(
            LaneConfig(str(lane_id), index + 1)
            for index, lane_id in enumerate(sorted(set(lanes)))
        )
        if existing is None:
            version = int(rule_version)
        else:
            version = max(int(rule_version), existing.rule_version + 1)
        return self.repository.publish(RuleConfig(
            rule_version=version,
            min_pairs=int(min_pairs),
            condition=str(condition),
            lanes=lane_values,
        ))

    def history(self):
        return self.repository.history()

