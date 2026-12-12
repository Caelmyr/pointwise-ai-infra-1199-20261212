from tempfile import TemporaryDirectory
import unittest

from coldlanes.lane_registry import ConfigRegistry, RuleConfig, RuleConflict
from coldlanes.lane_registry.contracts import LaneConfig


def rule(version, lanes=("lane-1", "lane-2")):
    return RuleConfig(
        version, 2, "transit",
        tuple(LaneConfig(name, index + 1) for index, name in enumerate(lanes)),
    )


class TestLaneRegistry(unittest.TestCase):
    def test_bootstrap_creates_default_rule(self):
        registry = ConfigRegistry()
        self.addCleanup(registry.close)
        current = registry.bootstrap()
        self.assertEqual(current.rule_version, 3)
        self.assertEqual(current.lane_ids(), ("lane-1", "lane-2"))

    def test_next_rule_version_becomes_current(self):
        registry = ConfigRegistry()
        self.addCleanup(registry.close)
        registry.publish(rule(3))
        current = registry.publish(rule(4))
        self.assertEqual(current.rule_version, 4)

    def test_older_rule_version_is_rejected(self):
        registry = ConfigRegistry()
        self.addCleanup(registry.close)
        registry.publish(rule(4))
        with self.assertRaises(RuleConflict):
            registry.publish(rule(3))

    def test_lane_identifiers_are_unique(self):
        registry = ConfigRegistry()
        self.addCleanup(registry.close)
        with self.assertRaises(ValueError):
            registry.publish(rule(3, ("lane-1", "lane-1")))

    def test_history_preserves_old_rule(self):
        registry = ConfigRegistry()
        self.addCleanup(registry.close)
        registry.publish(rule(3))
        registry.publish(rule(4, ("lane-1", "lane-2", "lane-3")))
        self.assertEqual([item.rule_version for item in registry.history()], [3, 4])

    def test_active_lane_change_survives_reopen(self):
        with TemporaryDirectory() as directory:
            path = f"{directory}/rules.db"
            registry = ConfigRegistry(path)
            registry.publish(rule(3))
            registry.set_active_lane(3, "lane-2", False)
            registry.close()
            reopened = ConfigRegistry(path)
            self.addCleanup(reopened.close)
            self.assertEqual(reopened.current().lane_ids(), ("lane-1",))

