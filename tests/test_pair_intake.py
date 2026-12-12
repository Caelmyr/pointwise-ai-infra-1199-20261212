import unittest

from coldlanes.pair_intake import PairIntake, normalize_pairs


def pair(**changes):
    value = {
        "pair_id": "p-1",
        "lane_id": "lane-1",
        "reference_c": "5",
        "logger_c": "3",
        "revision": 1,
        "rule_version": 3,
        "condition": "transit",
        "valid": True,
    }
    value.update(changes)
    return value


class TestPairIntake(unittest.TestCase):
    def test_decimal_pair_difference(self):
        result = normalize_pairs([pair()])
        self.assertEqual(result.records[0].difference, 2)

    def test_masked_pair_excluded_from_difference(self):
        result = normalize_pairs([pair(valid=False)])
        self.assertFalse(result.records[0].valid)
        self.assertIsNone(result.records[0].difference)

    def test_missing_valid_value_is_rejected(self):
        result = normalize_pairs([pair(reference_c="N/A")])
        self.assertEqual(result.records, ())
        self.assertIn("missing", result.rejected[0].reason)

    def test_identical_replay_is_not_counted_twice(self):
        result = normalize_pairs([pair(), pair()])
        self.assertEqual(len(result.records), 1)
        self.assertEqual(result.duplicate_count, 1)

    def test_new_revision_supersedes_old(self):
        result = normalize_pairs([pair(), pair(logger_c="2", revision=2)])
        self.assertEqual(result.records[0].revision, 2)
        self.assertEqual(result.superseded, (("p-1", 1),))

    def test_stale_revision_is_isolated(self):
        result = normalize_pairs([pair(revision=3), pair(revision=2)])
        self.assertEqual(result.records[0].revision, 3)
        self.assertEqual(result.rejected[0].reason, "stale-revision")

    def test_same_revision_conflict_is_isolated(self):
        result = normalize_pairs([pair(), pair(logger_c="2")])
        self.assertEqual(result.rejected[0].reason, "revision-conflict")

    def test_rule_filter_preserves_versions(self):
        result = normalize_pairs([pair(), pair(pair_id="old", rule_version=2)])
        self.assertEqual(
            [record.pair_id for record in result.for_rule(3)],
            ["p-1"],
        )

    def test_interface_returns_payload(self):
        payload = PairIntake().ingest([pair()])
        self.assertEqual(payload["records"][0]["lane_id"], "lane-1")

