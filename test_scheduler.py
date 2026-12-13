import sqlite3
import subprocess
import unittest
from types import SimpleNamespace
from scheduler import connect, enqueue, recover, run_one


class SchedulerTests(unittest.TestCase):
    def setUp(self):
        self.db = connect(':memory:')
        self.addCleanup(self.db.close)

    def row(self):
        return self.db.execute('SELECT * FROM jobs').fetchone()

    def run_job(self, now, code=0):
        return run_one(self.db, now, lambda *a, **kw: SimpleNamespace(returncode=code), lambda *a: None)

    def test_success_and_delay(self):
        enqueue(self.db, ['echo', 'hello'], delay=10, now=0)
        self.assertFalse(self.run_job(9))
        self.assertTrue(self.run_job(10))
        self.assertEqual(self.row()['status'], 'done')
        self.assertFalse(self.run_job(10))

    def test_retry_and_failure(self):
        enqueue(self.db, ['false'], retries=1, now=0)
        self.run_job(0, 1)
        self.assertEqual(self.row()['status'], 'queued')
        self.assertFalse(self.run_job(29))
        self.run_job(30, 1)
        self.assertEqual(self.row()['status'], 'failed')
        self.assertEqual(self.row()['attempts'], 2)

    def test_timeout(self):
        enqueue(self.db, ['sleep', '5'], now=0)
        def timeout(*a, **kw):
            raise subprocess.TimeoutExpired('sleep', 1)
        run_one(self.db, 0, timeout, lambda *a: None)
        self.assertEqual(self.row()['result'], 'timeout')
        self.assertEqual(self.row()['status'], 'failed')

    def test_recovery_requires_review(self):
        enqueue(self.db, ['echo'], now=0)
        self.db.execute("UPDATE jobs SET status='running'")
        self.assertEqual(recover(self.db), 1)
        self.assertEqual(self.row()['status'], 'review')
        self.assertFalse(self.run_job(10))

    def test_invalid_input(self):
        with self.assertRaises(ValueError):
            enqueue(self.db, [])


if __name__ == '__main__':
    unittest.main()
