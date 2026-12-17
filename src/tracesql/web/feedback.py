"""Private feedback storage and owner CLI."""

import argparse
import json
import os
import sqlite3
import sys
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path


CATEGORIES = ("Bug Report", "Feature Request", "Analysis Accuracy", "Usability", "General Feedback")
PAGES = frozenset({"landing", "static_xray", "debugger", "examples", "documentation"})
COMMENT_LIMIT = 2000
EMAIL_LIMIT = 254
RECORD_LIMIT = 10_000


@dataclass(frozen=True)
class FeedbackStore:
    directory: Path
    retention_days: int

    @classmethod
    def from_env(cls):
        directory = Path(os.environ.get("TRACESQL_FEEDBACK_DIR", ""))
        retention = int(os.environ.get("TRACESQL_FEEDBACK_RETENTION_DAYS", "90"))
        if not directory.is_absolute() or not 1 <= retention <= 365:
            raise ValueError("Configure an absolute private directory and retention of 1–365 days.")
        return cls(directory, retention)

    def connect(self, *, create=False):
        if not self.directory.is_dir() or self.directory.is_symlink():
            raise OSError("Feedback requires an existing private directory.")
        assets = Path(__file__).resolve().with_name("static")
        if self.directory.resolve().is_relative_to(assets.resolve()):
            raise OSError("Feedback storage cannot be placed in served assets.")
        database = self.directory / "feedback.sqlite3"
        if database.is_symlink() or (database.exists() and not database.is_file()):
            raise OSError("Feedback requires a regular database file.")
        if os.name != "nt":
            if self.directory.stat().st_mode & 0o077:
                raise OSError("Restrict feedback directory permissions to its owner.")
            if database.exists() and database.stat().st_mode & 0o077:
                raise OSError("Restrict feedback database permissions to its owner.")
        if create:
            descriptor = os.open(database, os.O_CREAT | os.O_WRONLY, 0o600)
            os.close(descriptor)
        db = sqlite3.connect(f"{database.as_uri()}?mode=rw", uri=True, timeout=2)
        db.row_factory = sqlite3.Row
        return db

    def prune(self, db, now):
        cutoff = (now - timedelta(days=self.retention_days)).isoformat()
        db.execute("PRAGMA secure_delete = ON")
        return db.execute("DELETE FROM feedback WHERE submitted_at <= ?", (cutoff,)).rowcount

    def submit(self, fields, version):
        now = datetime.now(timezone.utc)
        with closing(self.connect(create=True)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""
                CREATE TABLE IF NOT EXISTS feedback (
                    id INTEGER PRIMARY KEY,
                    rating INTEGER,
                    category TEXT NOT NULL,
                    comments TEXT NOT NULL,
                    email TEXT,
                    page TEXT NOT NULL,
                    application_version TEXT NOT NULL,
                    submitted_at TEXT NOT NULL
                )
            """)
            self.prune(db, now)
            if db.execute("SELECT COUNT(*) FROM feedback").fetchone()[0] >= RECORD_LIMIT:
                return False
            db.execute("""
                INSERT INTO feedback
                    (rating, category, comments, email, page, application_version, submitted_at)
                VALUES (:rating, :category, :comments, :email, :page, :version, :timestamp)
            """, {**fields, "version": version, "timestamp": now.isoformat()})
        return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("export", "prune"))
    args = parser.parse_args()
    try:
        store = FeedbackStore.from_env()
        with closing(store.connect()) as db, db:
            removed = store.prune(db, datetime.now(timezone.utc))
            if args.action == "export":
                for row in db.execute("""
                    SELECT rating, category, comments, email, page, application_version, submitted_at
                    FROM feedback ORDER BY id
                """):
                    print(json.dumps(dict(row)))
            else:
                print(f"Removed {removed} expired feedback record(s).")
    except (OSError, ValueError, sqlite3.Error):
        print("Feedback store is unavailable. Check its configuration and permissions.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
