import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from tracker import core

DAY = "2026-12-24"


class SavedLogTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.project = str(Path(tmp.name) / "shop")
        patcher = mock.patch.object(core, "DB_PATH", Path(tmp.name) / "t.sqlite3")
        patcher.start()
        self.addCleanup(patcher.stop)
        core.init()
        self.event("10:00")

    def event(self, clock):
        core.add_event(f"{DAY}T{clock}:00+05:30", self.project, "cursor_extension", "Development", f"Edited at {clock}")

    def set(self, **values):
        with core.db() as c:
            for key, value in values.items():
                c.execute(f"UPDATE logs SET {key}=?", (value,))

    def test_repeated_and_parallel_generation_keeps_one_log(self):
        threads = [threading.Thread(target=core.generate, args=(DAY,)) for _ in range(6)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        core.generate(DAY)
        self.assertEqual(len(core.logs()), 1)

    def test_approved_log_is_neither_duplicated_nor_changed(self):
        core.generate(DAY)
        self.set(status="approved")
        before = core.logs()
        self.event("12:00")
        self.assertEqual(core.generate(DAY)["preserved"], 1)
        self.assertEqual(core.logs(), before)

    def test_user_wording_survives_regeneration(self):
        core.generate(DAY)
        self.set(description="My own wording")
        self.event("12:00")
        core.generate(DAY)
        self.assertEqual(core.logs()[0]["description"], "My own wording")
        self.assertEqual(core.logs()[0]["seconds"], 180)

    def test_existing_duplicate_drafts_are_cleaned_but_reviewed_logs_kept(self):
        with core.db() as c:
            c.execute("DROP INDEX logs_one_per_day")
            for status in ("approved", "draft", "draft"):
                c.execute("INSERT INTO logs(day,project_id,description,original,status) VALUES(?,1,'x','x',?)", (DAY, status))
        core.init()
        self.assertEqual([row["status"] for row in core.logs()], ["approved"])


if __name__ == "__main__":
    unittest.main()
