"""Independent SQLite durability checks using only temporary synthetic data."""
import sqlite3
from contextlib import closing
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

WORKER = """
import sqlite3, sys, os
db = sqlite3.connect(sys.argv[1], timeout=20)
db.execute('PRAGMA synchronous=FULL')
mode = sys.argv[2]
if mode == 'increment':
    for _ in range(25):
        with db:
            db.execute('UPDATE counter SET n=n+1')
    db.close()
else:
    db.execute('BEGIN IMMEDIATE')
    db.execute('UPDATE counter SET n=n+1')
    if mode == 'committed':
        db.commit()
    os._exit(23)
"""

class ProcessDurabilityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = str(Path(self.tmp.name) / 'counter.db')
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('CREATE TABLE counter(n INTEGER NOT NULL)')
            db.execute('INSERT INTO counter VALUES (0)')

    def read(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            value = db.execute('SELECT n FROM counter').fetchone()[0]
        return value

    def worker(self, mode):
        return [sys.executable, '-c', WORKER, self.path, mode]

    def test_four_processes(self):
        processes = []
        try:
            for _ in range(4):
                processes.append(subprocess.Popen(self.worker('increment')))
            for p in processes:
                self.assertEqual(p.wait(timeout=30), 0)
        finally:
            for p in processes:
                if p.poll() is None:
                    p.kill()
                    p.wait()
        self.assertEqual(self.read(), 100)

    def test_abrupt_exit_before_commit(self):
        self.assertEqual(subprocess.run(self.worker('uncommitted'), timeout=30).returncode, 23)
        self.assertEqual(self.read(), 0)

    def test_abrupt_exit_after_commit(self):
        self.assertEqual(subprocess.run(self.worker('committed'), timeout=30).returncode, 23)
        self.assertEqual(self.read(), 1)
