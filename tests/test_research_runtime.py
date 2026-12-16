import tempfile
import unittest
from pathlib import Path

from research_runtime import ResearchQueue
from research_runtime.contracts import Task


class QueueTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.queue = ResearchQueue(Path(self.tmp.name) / "runtime.sqlite3", lease_seconds=10)

    def tearDown(self):
        self.tmp.cleanup()

    def test_idempotent_submit_returns_same_job(self):
        task = Task("aean", "unit_test", "same-key", {"suite": "small"})
        first = self.queue.submit(task)
        self.assertEqual(first, self.queue.submit(task))
        with self.assertRaises(ValueError):
            self.queue.submit(Task("aean", "unit_test", "same-key", {"suite": "different"}))

    def test_atomic_claim_and_stale_token_rejected(self):
        job_id = self.queue.submit(Task("agfii", "static_check", "claim-key", {}))
        claimed = self.queue.claim("worker-a")
        self.assertEqual(job_id, claimed["job_id"])
        self.assertIsNone(self.queue.claim("worker-b"))
        self.assertFalse(self.queue.complete(job_id, "not-the-token", {}))
        self.assertTrue(self.queue.complete(job_id, claimed["lease_token"], {"ok": True}))

    def test_pause_blocks_claim_and_resume_allows_it(self):
        self.queue.submit(Task("aean", "smoke_test", "pause-key", {}))
        self.queue.pause()
        self.assertIsNone(self.queue.claim("worker"))
        self.queue.resume()
        self.assertIsNotNone(self.queue.claim("worker"))

    def test_expired_lease_reclaimed_and_old_worker_fenced(self):
        job_id = self.queue.submit(Task("aean", "benchmark", "lease-key", {}))
        claimed = self.queue.claim("worker")
        with self.queue._connect() as db:
            db.execute("UPDATE jobs SET lease_until=0 WHERE job_id=?", (job_id,))
        self.assertEqual(1, self.queue.recover_expired())
        self.assertFalse(self.queue.complete(job_id, claimed["lease_token"], {}))
        replacement = self.queue.claim("worker-2")
        self.assertEqual(job_id, replacement["job_id"])

    def test_contract_rejects_unknown_project_and_kind(self):
        with self.assertRaises(ValueError):
            self.queue.submit(Task("unknown", "unit_test", "bad-project", {}))
        with self.assertRaises(ValueError):
            self.queue.submit(Task("aean", "arbitrary_shell", "bad-kind", {}))


if __name__ == "__main__":
    unittest.main()
