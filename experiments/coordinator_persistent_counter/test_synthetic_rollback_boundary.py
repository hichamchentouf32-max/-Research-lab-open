"""Independent synthetic rollback experiment; no production keys or content."""
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path


def store(path, value):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS state (id INTEGER PRIMARY KEY CHECK(id=1), epoch INTEGER NOT NULL CHECK(epoch>=0))")
        db.execute("INSERT INTO state VALUES (1, ?) ON CONFLICT(id) DO UPDATE SET epoch=excluded.epoch", (value,))


def read(path):
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True)) as db:
        row = db.execute("SELECT epoch FROM state WHERE id=1").fetchone()
        if row is None or type(row[0]) is not int or row[0] < 0:
            raise ValueError("invalid state")
        return row[0]


def snapshot(source, target):
    with closing(sqlite3.connect(source)) as src, closing(sqlite3.connect(target)) as dst:
        src.backup(dst)


def accepts(local, authority):
    try:
        return read(local) == read(authority)
    except (sqlite3.Error, ValueError):
        return False


class SyntheticRollbackTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name).resolve()
        self.local = root / "local.db"
        self.authority = root / "authority.db"
        self.old = root / "old.db"
        store(self.local, 1)
        store(self.authority, 1)
        snapshot(self.local, self.old)
        store(self.authority, 2)
        store(self.local, 2)

    def test_current_state(self):
        self.assertTrue(accepts(self.local, self.authority))

    def test_restored_local_state_rejected(self):
        snapshot(self.old, self.local)
        self.assertFalse(accepts(self.local, self.authority))

    def test_missing_authority_rejected(self):
        self.authority.unlink()
        self.assertFalse(accepts(self.local, self.authority))
        self.assertFalse(self.authority.exists())

    def test_future_local_state_rejected(self):
        store(self.local, 3)
        self.assertFalse(accepts(self.local, self.authority))

    def test_joint_restore_documents_trust_boundary(self):
        snapshot(self.old, self.local)
        snapshot(self.old, self.authority)
        # A jointly restored authority is not independent. This is a
        # negative control, not evidence of protection against joint rollback.
        self.assertTrue(accepts(self.local, self.authority))
