"""SQLite-backed rule and lane registry."""
import sqlite3

from .contracts import DEFAULT_RULE, LaneConfig, RuleConfig, RuleConflict


class ConfigRegistry:
    def __init__(self, database=":memory:"):
        self.connection = sqlite3.connect(database, check_same_thread=False)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.execute("PRAGMA foreign_keys=ON")
        self._schema()

    def _schema(self):
        self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS calibration_rules (
                rule_version INTEGER PRIMARY KEY,
                min_pairs INTEGER NOT NULL CHECK (min_pairs > 0),
                condition TEXT NOT NULL,
                active INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS route_lanes (
                rule_version INTEGER NOT NULL,
                lane_id TEXT NOT NULL,
                position INTEGER NOT NULL,
                active INTEGER NOT NULL,
                PRIMARY KEY (rule_version, lane_id),
                FOREIGN KEY (rule_version) REFERENCES calibration_rules(rule_version)
            );
            """
        )
        self.connection.commit()

    def close(self):
        self.connection.close()

    def bootstrap(self, rule: RuleConfig = DEFAULT_RULE) -> RuleConfig:
        current = self.current()
        if current is None:
            return self.publish(rule)
        return current

    def current(self) -> RuleConfig | None:
        row = self.connection.execute(
            """
            SELECT rule_version, min_pairs, condition
            FROM calibration_rules WHERE active = 1
            ORDER BY rule_version DESC LIMIT 1
            """
        ).fetchone()
        if row is None:
            return None
        lanes = self.connection.execute(
            """
            SELECT lane_id, position, active FROM route_lanes
            WHERE rule_version = ? ORDER BY position, lane_id
            """,
            (row["rule_version"],),
        ).fetchall()
        return RuleConfig(
            row["rule_version"],
            row["min_pairs"],
            row["condition"],
            tuple(LaneConfig(item["lane_id"], item["position"], bool(item["active"]))
                  for item in lanes),
        )

    def publish(self, rule: RuleConfig) -> RuleConfig:
        lanes = tuple(
            LaneConfig(str(lane.lane_id).strip(), int(lane.position), bool(lane.active))
            for lane in rule.lanes
        )
        if not lanes or any(not lane.lane_id for lane in lanes):
            raise ValueError("at least one named lane is required")
        if len({lane.lane_id for lane in lanes}) != len(lanes):
            raise ValueError("lane identifiers must be unique")
        if rule.rule_version < 1 or rule.min_pairs < 1:
            raise ValueError("rule version and pair threshold must be positive")
        with self.connection:
            current = self.current()
            if current is not None and rule.rule_version <= current.rule_version:
                raise RuleConflict("rule version must increase")
            self.connection.execute(
                "UPDATE calibration_rules SET active = 0 WHERE active = 1"
            )
            self.connection.execute(
                "INSERT INTO calibration_rules(rule_version, min_pairs, condition, active) VALUES (?, ?, ?, 1)",
                (rule.rule_version, rule.min_pairs, rule.condition),
            )
            ordered = sorted(lanes, key=lambda item: item.position)
            self.connection.executemany(
                "INSERT INTO route_lanes(rule_version, lane_id, position, active) VALUES (?, ?, ?, ?)",
                [(rule.rule_version, lane.lane_id, lane.position, int(lane.active))
                 for lane in ordered],
            )
        return self.current()

    def set_active_lane(self, rule_version: int, lane_id: str, active: bool) -> RuleConfig:
        with self.connection:
            result = self.connection.execute(
                "UPDATE route_lanes SET active = ? WHERE rule_version = ? AND lane_id = ?",
                (int(active), rule_version, lane_id),
            )
            if result.rowcount != 1:
                raise KeyError("unknown lane")
        current = self.current()
        if current is None or not current.lane_ids():
            raise ValueError("at least one active lane is required")
        return current

    def history(self) -> tuple[RuleConfig, ...]:
        versions = [
            row["rule_version"] for row in self.connection.execute(
                "SELECT rule_version FROM calibration_rules ORDER BY rule_version"
            )
        ]
        result = []
        for version in versions:
            row = self.connection.execute(
                "SELECT rule_version, min_pairs, condition FROM calibration_rules WHERE rule_version = ?",
                (version,),
            ).fetchone()
            lanes = self.connection.execute(
                "SELECT lane_id, position, active FROM route_lanes WHERE rule_version = ? ORDER BY position",
                (version,),
            ).fetchall()
            result.append(RuleConfig(
                row["rule_version"], row["min_pairs"], row["condition"],
                tuple(LaneConfig(item["lane_id"], item["position"], bool(item["active"]))
                      for item in lanes),
            ))
        return tuple(result)

