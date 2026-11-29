"""Project storage in a dedicated database, with immutable analysis runs."""
import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as con:
            con.executescript("""
                CREATE TABLE IF NOT EXISTS mi_runs (
                    id TEXT PRIMARY KEY, workspace TEXT NOT NULL, created_at TEXT NOT NULL,
                    name TEXT NOT NULL, inchikey TEXT NOT NULL, payload TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS mi_runs_workspace ON mi_runs(workspace, created_at);
                CREATE TABLE IF NOT EXISTS mi_imports (
                    id TEXT PRIMARY KEY, workspace TEXT NOT NULL, fingerprint TEXT NOT NULL,
                    created_at TEXT NOT NULL, payload TEXT NOT NULL,
                    UNIQUE(workspace, fingerprint));
            """)

    @contextmanager
    def connection(self):
        con = sqlite3.connect(self.path, timeout=30)
        try:
            con.execute("PRAGMA foreign_keys=ON")
            with con:
                yield con
        finally:
            con.close()

    def save(self, workspace, record, predictions, error=""):
        payload = {
            "run_id": uuid4().hex, "created_at": now(), "compound": record,
            "predictions": predictions, "prediction_status": "complete" if predictions else "unavailable",
            "prediction_error": error,
        }
        with self.connection() as con:
            con.execute("INSERT INTO mi_runs VALUES (?,?,?,?,?,?)",
                        (payload["run_id"], workspace, payload["created_at"], record["name"],
                         record["inchikey"], json.dumps(payload, allow_nan=False)))
        return payload

    def history(self, workspace):
        with self.connection() as con:
            return [json.loads(row[0]) for row in con.execute(
                "SELECT payload FROM mi_runs WHERE workspace=? ORDER BY created_at DESC, rowid DESC",
                (workspace,)).fetchall()]

    def import_predictions(self, workspace, rows):
        added = 0
        with self.connection() as con:
            for row in rows:
                fingerprint = hashlib.sha256(json.dumps(
                    {key: row[key] for key in ("inchikey", "platform", "model_version", "endpoint", "value", "unit")},
                    sort_keys=True).encode()).hexdigest()
                cursor = con.execute("INSERT OR IGNORE INTO mi_imports VALUES(?,?,?,?,?)",
                                     (uuid4().hex, workspace, fingerprint, now(), json.dumps(row, allow_nan=False)))
                added += cursor.rowcount
        return added

    def imported(self, workspace):
        with self.connection() as con:
            return [json.loads(row[0]) for row in con.execute(
                "SELECT payload FROM mi_imports WHERE workspace=? ORDER BY rowid", (workspace,))]

    def backup(self, destination):
        with self.connection() as source:
            target = sqlite3.connect(destination)
            try:
                source.backup(target)
            finally:
                target.close()
