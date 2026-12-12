"""Transactional SQLite store for evidence, certificates and claims."""
from datetime import datetime, timezone
import json
import sqlite3

from .contracts import (
    Claim,
    LedgerConflict,
    ReleaseCertificate,
    encode_biases,
    encode_lane_evidence,
    encode_lanes,
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class ReleaseLedger:
    def __init__(self, database=":memory:"):
        self.connection = sqlite3.connect(database, check_same_thread=False)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.execute("PRAGMA foreign_keys=ON")
        self._schema()

    def _schema(self):
        self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS ledger_settings (
                name TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS paired_readings (
                pair_id TEXT PRIMARY KEY,
                lane_id TEXT NOT NULL,
                reference_c TEXT,
                logger_c TEXT,
                revision INTEGER NOT NULL,
                rule_version INTEGER NOT NULL,
                condition TEXT NOT NULL,
                valid INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS lane_calibrations (
                rule_version INTEGER NOT NULL,
                lane_id TEXT NOT NULL,
                pair_count INTEGER NOT NULL,
                bias TEXT,
                digest TEXT NOT NULL,
                saved_at TEXT NOT NULL,
                PRIMARY KEY (rule_version, lane_id, digest)
            );
            CREATE TABLE IF NOT EXISTS release_certificates (
                certificate_id TEXT PRIMARY KEY,
                kind TEXT NOT NULL,
                rule_version INTEGER NOT NULL,
                lanes_json TEXT NOT NULL,
                biases_json TEXT NOT NULL,
                evidence_json TEXT NOT NULL,
                evidence_digest TEXT NOT NULL,
                status TEXT NOT NULL,
                issued_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS release_claims (
                claim_id TEXT PRIMARY KEY,
                certificate_id TEXT NOT NULL,
                lane_id TEXT NOT NULL,
                consignment_id TEXT NOT NULL,
                rule_version INTEGER NOT NULL,
                bias TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE (certificate_id, lane_id),
                FOREIGN KEY (certificate_id) REFERENCES release_certificates(certificate_id)
            );
            """
        )
        self._migrate()
        self.connection.commit()

    def _columns(self, table: str) -> set[str]:
        return {
            row["name"] for row in self.connection.execute(f"PRAGMA table_info({table})")
        }

    def _migrate(self):
        columns = self._columns("release_certificates")
        if "strategy" not in columns:
            self.connection.execute(
                "ALTER TABLE release_certificates ADD COLUMN strategy TEXT NOT NULL DEFAULT ''"
            )
        if "lane_evidence_json" not in columns:
            self.connection.execute(
                "ALTER TABLE release_certificates ADD COLUMN lane_evidence_json TEXT NOT NULL DEFAULT '{}'"
            )

    def close(self):
        self.connection.close()

    def setting(self, name: str) -> str | None:
        row = self.connection.execute(
            "SELECT value FROM ledger_settings WHERE name = ?", (name,)
        ).fetchone()
        return None if row is None else row["value"]

    def set_setting(self, name: str, value: str) -> None:
        with self.connection:
            self.connection.execute(
                """
                INSERT INTO ledger_settings(name, value) VALUES (?, ?)
                ON CONFLICT(name) DO UPDATE SET value = excluded.value
                """,
                (name, value),
            )

    def save_pairs(self, records) -> int:
        inserted = 0
        with self.connection:
            for record in records:
                current = self.connection.execute(
                    "SELECT revision FROM paired_readings WHERE pair_id = ?",
                    (record.pair_id,),
                ).fetchone()
                if current is not None and record.revision < current["revision"]:
                    continue
                self.connection.execute(
                    """
                    INSERT INTO paired_readings(
                        pair_id, lane_id, reference_c, logger_c, revision,
                        rule_version, condition, valid
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(pair_id) DO UPDATE SET
                        lane_id=excluded.lane_id,
                        reference_c=excluded.reference_c,
                        logger_c=excluded.logger_c,
                        revision=excluded.revision,
                        rule_version=excluded.rule_version,
                        condition=excluded.condition,
                        valid=excluded.valid
                    WHERE excluded.revision >= paired_readings.revision
                    """,
                    (
                        record.pair_id,
                        record.lane_id,
                        None if record.reference_c is None else format(record.reference_c, "f"),
                        None if record.logger_c is None else format(record.logger_c, "f"),
                        record.revision,
                        record.rule_version,
                        record.condition,
                        int(record.valid),
                    ),
                )
                inserted += 1
        return inserted

    def pair_rows(self) -> tuple[dict, ...]:
        rows = self.connection.execute(
            """
            SELECT pair_id, lane_id, reference_c, logger_c, revision,
                   rule_version, condition, valid
            FROM paired_readings ORDER BY pair_id
            """
        ).fetchall()
        return tuple(dict(row) for row in rows)

    def save_report(self, report) -> None:
        saved_at = utc_now()
        with self.connection:
            for lane in report.estimates:
                self.connection.execute(
                    """
                    INSERT OR IGNORE INTO lane_calibrations(
                        rule_version, lane_id, pair_count, bias, digest, saved_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        report.rule_version,
                        lane.lane_id,
                        lane.pair_count,
                        None if lane.bias is None else format(lane.bias, "f"),
                        ",".join(lane.evidence_ids),
                        saved_at,
                    ),
                )

    def issue_certificate(
        self,
        certificate_id,
        kind,
        rule_version,
        lanes,
        biases,
        evidence_ids,
        evidence_digest,
        strategy="",
        lane_evidence=None,
    ) -> ReleaseCertificate:
        lanes = tuple(lanes)
        biases = dict(biases)
        evidence_ids = tuple(evidence_ids)
        lane_evidence = {
            lane_id: tuple((pair_id, difference, int(revision))
                           for pair_id, difference, revision in rows)
            for lane_id, rows in (lane_evidence or {}).items()
        }
        strategy = str(strategy)
        if not lanes or set(lanes) != set(biases):
            raise ValueError("certificate scope and biases must match")
        issued_at = utc_now()
        with self.connection:
            existing = self.get(certificate_id)
            if existing is not None:
                if (
                    existing.kind != kind
                    or existing.rule_version != rule_version
                    or existing.lanes != lanes
                    or existing.biases != biases
                    or existing.evidence_ids != evidence_ids
                    or existing.strategy != strategy
                    or existing.evidence_digest != evidence_digest
                    or existing.lane_evidence != lane_evidence
                ):
                    raise LedgerConflict("certificate identity collision")
                return existing
            self.connection.execute(
                """
                INSERT INTO release_certificates(
                    certificate_id, kind, rule_version, lanes_json, biases_json,
                    evidence_json, evidence_digest, status, issued_at,
                    strategy, lane_evidence_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'active', ?, ?, ?)
                """,
                (
                    certificate_id,
                    kind,
                    rule_version,
                    encode_lanes(lanes),
                    encode_biases(biases),
                    json.dumps(list(evidence_ids), separators=(",", ":")),
                    evidence_digest,
                    issued_at,
                    strategy,
                    encode_lane_evidence(lane_evidence),
                ),
            )
        return self.get(certificate_id)

    def get(self, certificate_id: str) -> ReleaseCertificate | None:
        row = self.connection.execute(
            "SELECT * FROM release_certificates WHERE certificate_id = ?",
            (certificate_id,),
        ).fetchone()
        if row is None:
            return None
        lane_evidence = {
            lane_id: tuple((pair_id, difference, int(revision))
                           for pair_id, difference, revision in rows)
            for lane_id, rows in json.loads(row["lane_evidence_json"]).items()
        }
        return ReleaseCertificate(
            certificate_id=row["certificate_id"],
            kind=row["kind"],
            rule_version=row["rule_version"],
            lanes=tuple(json.loads(row["lanes_json"])),
            biases=dict(json.loads(row["biases_json"])),
            evidence_ids=tuple(json.loads(row["evidence_json"])),
            evidence_digest=row["evidence_digest"],
            status=row["status"],
            issued_at=row["issued_at"],
            strategy=row["strategy"],
            lane_evidence=lane_evidence,
        )

    def certificates(self) -> tuple[ReleaseCertificate, ...]:
        ids = [
            row["certificate_id"] for row in self.connection.execute(
                "SELECT certificate_id FROM release_certificates ORDER BY issued_at, certificate_id"
            )
        ]
        return tuple(self.get(certificate_id) for certificate_id in ids)

    def add_claim(
        self,
        certificate_id,
        lane_id,
        consignment_id,
        rule_version,
        bias,
        claim_id,
    ) -> Claim:
        created_at = utc_now()
        with self.connection:
            existing = self.connection.execute(
                "SELECT * FROM release_claims WHERE certificate_id = ? AND lane_id = ?",
                (certificate_id, lane_id),
            ).fetchone()
            if existing is not None:
                if existing["consignment_id"] != consignment_id:
                    raise LedgerConflict("lane already consumed for another consignment")
                return self._claim(existing)
            self.connection.execute(
                """
                INSERT INTO release_claims(
                    claim_id, certificate_id, lane_id, consignment_id,
                    rule_version, bias, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    claim_id, certificate_id, lane_id, consignment_id,
                    rule_version, bias, created_at,
                ),
            )
            row = self.connection.execute(
                "SELECT * FROM release_claims WHERE claim_id = ?",
                (claim_id,),
            ).fetchone()
        return self._claim(row)

    def _claim(self, row) -> Claim:
        return Claim(
            claim_id=row["claim_id"],
            certificate_id=row["certificate_id"],
            lane_id=row["lane_id"],
            consignment_id=row["consignment_id"],
            rule_version=row["rule_version"],
            bias=row["bias"],
            created_at=row["created_at"],
        )

    def claims(self) -> tuple[Claim, ...]:
        return tuple(self._claim(row) for row in self.connection.execute(
            "SELECT * FROM release_claims ORDER BY created_at, claim_id"
        ).fetchall())

    def counts(self) -> dict:
        return {
            name: self.connection.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
            for name in (
                "paired_readings",
                "lane_calibrations",
                "release_certificates",
                "release_claims",
            )
        }

