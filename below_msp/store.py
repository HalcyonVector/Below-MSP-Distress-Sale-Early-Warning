"""Transactional local source archive with point-in-time observations."""

import hashlib
import json
import sqlite3
import zlib
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def json_bytes(value):
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def digest(content):
    return hashlib.sha256(content).hexdigest()


def timestamp(value=None):
    value = value or datetime.now(timezone.utc)
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    if value.tzinfo is None:
        raise ValueError("Timestamp requires a timezone")
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds")


SCHEMA = """
CREATE TABLE IF NOT EXISTS raw (
    sha256 TEXT PRIMARY KEY,
    compressed BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS fetch (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL,
    source_url TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    raw_sha256 TEXT REFERENCES raw(sha256),
    license TEXT NOT NULL,
    status TEXT NOT NULL,
    rows INTEGER NOT NULL,
    rejected INTEGER NOT NULL,
    detail TEXT
);
CREATE TABLE IF NOT EXISTS observation (
    id INTEGER PRIMARY KEY,
    fetch_id INTEGER NOT NULL REFERENCES fetch(id),
    kind TEXT NOT NULL,
    record_id TEXT NOT NULL,
    day TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    payload TEXT NOT NULL,
    UNIQUE(fetch_id, kind, record_id)
);
CREATE INDEX IF NOT EXISTS observation_key ON observation(kind, record_id, fetch_id DESC);
CREATE INDEX IF NOT EXISTS observation_day ON observation(kind, day);
CREATE TABLE IF NOT EXISTS warning (
    issued_on TEXT PRIMARY KEY,
    issued_at TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    payload BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS locked_outcomes (
    target_day TEXT NOT NULL,
    locked_at TEXT NOT NULL,
    payload BLOB NOT NULL,
    PRIMARY KEY(target_day, locked_at)
);
"""


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys = ON")
            with db:
                yield db
        finally:
            db.close()

    def record(self, source, url, license_name, raw, records, *, fetched_at=None,
               rejected=0, error=None, detail=None):
        """Commit the fetch and its accepted versions together."""
        fetched_at = timestamp(fetched_at)
        fingerprint = digest(raw) if raw is not None else None
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if raw is not None:
                db.execute("INSERT OR IGNORE INTO raw VALUES (?, ?)",
                           (fingerprint, zlib.compress(raw)))
            fetch_id = db.execute(
                """INSERT INTO fetch
                   (source, source_url, fetched_at, raw_sha256, license, status, rows, rejected, detail)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (source, url, fetched_at, fingerprint, license_name,
                 "error" if error else "ok", len(records), rejected, error or detail),
            ).lastrowid
            for kind, native_id, row in records:
                key = f"{source}:{native_id}"
                payload = json_bytes(row)
                content_hash = digest(payload)
                db.execute(
                    """INSERT INTO observation (fetch_id, kind, record_id, day, content_hash, payload)
                       SELECT ?, ?, ?, ?, ?, ?
                       WHERE ? IS NOT (SELECT content_hash FROM observation
                                       WHERE kind = ? AND record_id = ?
                                       ORDER BY fetch_id DESC LIMIT 1)""",
                    (fetch_id, kind, key, row["day"], content_hash, payload.decode(),
                     content_hash, kind, key),
                )
        return {"fetch_id": fetch_id, "rows": len(records), "rejected": rejected,
                "raw_sha256": fingerprint, "status": "error" if error else "ok"}

    def read(self, kind, *, since=None, until=None, cutoff=None, versions=False):
        conditions = ["o.kind = ?"]
        parameters = [kind]
        if until:
            conditions.append("o.day <= ?")
            parameters.append(str(until))
        if since:
            conditions.append("o.day >= ?")
            parameters.append(str(since))
        if cutoff:
            conditions.append("f.fetched_at <= ?")
            parameters.append(timestamp(cutoff))
        query = f"""
            SELECT * FROM (
                SELECT o.record_id, o.payload, o.content_hash, f.source, f.source_url,
                       f.fetched_at, f.raw_sha256, f.license,
                       row_number() OVER (
                           PARTITION BY o.record_id ORDER BY f.fetched_at DESC, o.id DESC
                       ) AS version_rank
                FROM observation AS o JOIN fetch AS f ON f.id = o.fetch_id
                WHERE {' AND '.join(conditions)}
            )
            WHERE version_rank = 1 OR ?
            ORDER BY version_rank DESC, record_id
        """
        with self.connect() as db:
            return [
                {"record_id": row["record_id"], "source": row["source"],
                 "source_url": row["source_url"], "fetched_at": row["fetched_at"],
                 "raw_sha256": row["raw_sha256"], "license": row["license"],
                 "content_sha256": row["content_hash"], **json.loads(row["payload"])}
                for row in db.execute(query, (*parameters, versions))
            ]

    def health(self):
        with self.connect() as db:
            rows = db.execute("""
                SELECT f.source, f.fetched_at AS last_attempt_at, f.status AS last_status,
                       f.detail AS last_detail, f.rows AS last_rows, f.rejected AS last_rejected,
                       (SELECT max(o.day) FROM observation o JOIN fetch sf ON sf.id = o.fetch_id
                        WHERE sf.source = f.source AND o.kind IN ('price', 'arrival')) AS latest_report_day,
                       (SELECT sum(s.rows) FROM fetch s WHERE s.source = f.source
                        AND s.status = 'ok'
                        AND julianday(s.fetched_at) >= julianday(f.fetched_at) - 1)
                        AS rows_in_recent_fetches,
                       (SELECT max(s.fetched_at) FROM fetch s
                        WHERE s.source = f.source AND s.status = 'ok') AS last_success_at,
                       (SELECT count(*) FROM fetch e WHERE e.source = f.source AND e.status = 'error'
                        AND e.id > coalesce((SELECT max(s.id) FROM fetch s
                            WHERE s.source = f.source AND s.status = 'ok'), 0)) AS error_streak
                FROM fetch f WHERE f.id IN (SELECT max(id) FROM fetch GROUP BY source)
                ORDER BY f.source
            """)
            return [dict(row) for row in rows]

    def cached_response(self, source, url, *, limit_error):
        with self.connect() as db:
            row = db.execute(
                """SELECT f.status, r.compressed FROM fetch f JOIN raw r ON r.sha256 = f.raw_sha256
                   WHERE f.source = ? AND f.source_url = ? AND (f.status = 'ok' OR f.detail = ?)
                   ORDER BY f.id DESC LIMIT 1""",
                (source, url, limit_error),
            ).fetchone()
        return (row["status"], zlib.decompress(row["compressed"])) if row else None

    def completed_urls(self, source):
        with self.connect() as db:
            return [row[0] for row in db.execute(
                "SELECT DISTINCT source_url FROM fetch WHERE source = ? AND status = 'ok'", (source,)
            )]

    def register(self, issue_day, issued_at, batch):
        payload = json_bytes(batch)
        with self.connect() as db:
            inserted = db.execute(
                "INSERT OR IGNORE INTO warning VALUES (?, ?, ?, ?)",
                (str(issue_day), timestamp(issued_at), digest(payload), payload),
            ).rowcount
            row = db.execute("SELECT * FROM warning WHERE issued_on = ?",
                             (str(issue_day),)).fetchone()
        return bool(inserted), decode_warning(row)

    def warnings(self, until):
        with self.connect() as db:
            return [decode_warning(row) for row in db.execute(
                "SELECT * FROM warning WHERE issued_on <= ? ORDER BY issued_on", (str(until),)
            )]

    def warning_on(self, issue_day):
        with self.connect() as db:
            row = db.execute("SELECT * FROM warning WHERE issued_on = ?", (str(issue_day),)).fetchone()
        return decode_warning(row) if row else None

    def outcomes_at(self, day, lock_time, *, rows=None):
        key = str(day), timestamp(lock_time)
        with self.connect() as db:
            if rows is not None:
                db.execute("INSERT OR IGNORE INTO locked_outcomes VALUES (?, ?, ?)",
                           (*key, json_bytes(rows)))
            stored = db.execute(
                "SELECT payload FROM locked_outcomes WHERE target_day = ? AND locked_at = ?", key
            ).fetchone()
        return json.loads(stored["payload"]) if stored else None

    def merge(self, path):
        """Copy fetches and observation versions from another archive, skipping duplicates.

        Fetch identity is (source, source_url, fetched_at, raw_sha256). Warning receipts
        and locked outcomes stay with the archive that issued them.
        """
        copied = {"fetch": 0, "observation": 0, "raw": 0}
        with self.connect() as db:
            db.execute("ATTACH DATABASE ? AS other", (str(Path(path)),))
            db.execute("BEGIN IMMEDIATE")
            try:
                copied["raw"] = db.execute(
                    "INSERT OR IGNORE INTO raw SELECT sha256, compressed FROM other.raw").rowcount
                for fetch in db.execute("SELECT * FROM other.fetch ORDER BY id").fetchall():
                    key = (fetch["source"], fetch["source_url"], fetch["fetched_at"], fetch["raw_sha256"])
                    if db.execute("""SELECT 1 FROM fetch WHERE source = ? AND source_url = ?
                                     AND fetched_at = ? AND raw_sha256 IS ?""", key).fetchone():
                        continue
                    fetch_id = db.execute(
                        """INSERT INTO fetch (source, source_url, fetched_at, raw_sha256, license,
                                              status, rows, rejected, detail)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (*key[:4], fetch["license"], fetch["status"], fetch["rows"],
                         fetch["rejected"], fetch["detail"]),
                    ).lastrowid
                    copied["fetch"] += 1
                    copied["observation"] += db.execute(
                        """INSERT INTO observation (fetch_id, kind, record_id, day, content_hash, payload)
                           SELECT ?, kind, record_id, day, content_hash, payload
                           FROM other.observation WHERE fetch_id = ?""",
                        (fetch_id, fetch["id"]),
                    ).rowcount
            finally:
                db.commit()
                db.execute("DETACH DATABASE other")
        return copied

    def backup(self, path):
        with self.connect() as db, sqlite3.connect(path) as destination:
            db.backup(destination)


def decode_warning(row):
    payload = row["payload"]
    if digest(payload) != row["sha256"]:
        raise ValueError(f"Warning checksum mismatch for {row['issued_on']}")
    return {"issued_on": row["issued_on"], "issued_at": row["issued_at"],
            "sha256": row["sha256"], "batch": json.loads(payload)}
