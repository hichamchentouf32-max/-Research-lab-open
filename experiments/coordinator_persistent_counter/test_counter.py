"""Synthetic local-only counter; assumes trusted separate database."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

def advance(path, candidate):
    if type(candidate) is not int or not 0 <= candidate <= 2**63-1:
        raise ValueError("invalid version")
    db = sqlite3.connect(path, isolation_level=None)
    try:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS authority (id INTEGER PRIMARY KEY CHECK(id=1), version INTEGER NOT NULL)")
        db.execute("INSERT OR IGNORE INTO authority VALUES (1, 0)")
        current = db.execute("SELECT version FROM authority WHERE id=1").fetchone()[0]
        if candidate < current:
            db.rollback()
            return False
        db.execute("UPDATE authority SET version=? WHERE id=1", (candidate,))
        db.commit()
        return True
    finally:
        db.close()

class CounterTests(unittest.TestCase):
    def test_restart_and_stale(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "authority.db"
            self.assertTrue(advance(path, 8))
            self.assertFalse(advance(path, 7))
            self.assertTrue(advance(path, 8))
            self.assertTrue(advance(path, 9))

    def test_invalid(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "authority.db"
            for value in (-1, True, "8", 2**63):
                with self.assertRaises(ValueError):
                    advance(path, value)

if __name__ == "__main__":
    unittest.main()
