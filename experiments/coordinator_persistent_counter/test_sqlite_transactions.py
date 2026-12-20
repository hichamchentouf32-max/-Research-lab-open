"""Independent synthetic SQLite transaction tests; no external systems."""
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

class TransactionTests(unittest.TestCase):
    def test_concurrent_increments(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "counter.db"
            with sqlite3.connect(p) as c:
                c.execute("CREATE TABLE counter (n INTEGER NOT NULL)")
                c.execute("INSERT INTO counter VALUES (0)")
            def worker(_):
                with sqlite3.connect(p, timeout=15) as c:
                    for i in range(25):
                        c.execute("UPDATE counter SET n=n+1")
            with ThreadPoolExecutor(max_workers=4) as pool:
                list(pool.map(worker, range(4)))
            with sqlite3.connect(p) as c:
                self.assertEqual(c.execute("SELECT n FROM counter").fetchone()[0], 100)

    def test_uncommitted_update_discarded(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "counter.db"
            with sqlite3.connect(p) as c:
                c.execute("CREATE TABLE counter (n INTEGER NOT NULL)")
                c.execute("INSERT INTO counter VALUES (7)")
            c = sqlite3.connect(p)
            c.execute("UPDATE counter SET n=8")
            c.close()
            with sqlite3.connect(p) as c:
                self.assertEqual(c.execute("SELECT n FROM counter").fetchone()[0], 7)

if __name__ == "__main__":
    unittest.main()
