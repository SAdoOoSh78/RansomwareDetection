"""
Tests for the alert system and the database  (Owner: Ammar)

Run from the project folder:
    python -m unittest alerts.test_alerts -v

Every test uses its own temporary database, so your real data is not touched.
"""

import os
import shutil
import sys
import tempfile
import unittest

# Use the project folder (not this folder) to find the modules
sys.path[0] = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

from alerts.alerts import AlertStore  # noqa: E402
from alerts.alert_db import AlertDatabase as Database, DataError, safe_read  # noqa: E402


class AlertTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db_path = os.path.join(self.tmp, "data", "test.db")
        self.log_file = os.path.join(self.tmp, "data", "alerts.log")
        self.watched = os.path.join(self.tmp, "watched")
        os.makedirs(self.watched)
        self.store = AlertStore(self.db_path, self.watched, self.log_file)

    def tearDown(self):
        for handler in list(self.store.log.handlers):
            handler.close()
            self.store.log.removeHandler(handler)
        shutil.rmtree(self.tmp, ignore_errors=True)

    # A3 ---------------------------------------------------------------
    def test_alert_has_all_fields(self):
        alert = self.store.add("25 file changes in 5s", change_count=25, window_seconds=5)
        self.assertEqual(alert["level"], "Warning")
        self.assertEqual(alert["reason"], "25 file changes in 5s")
        self.assertEqual(alert["change_count"], 25)
        self.assertEqual(alert["window_seconds"], 5)
        self.assertEqual(alert["status"], "open")
        self.assertTrue(alert["time"])

    def test_level_critical(self):
        self.assertEqual(self.store.add("many", change_count=45)["level"], "Critical")

    def test_level_critical_for_bad_extension(self):
        folder2 = os.path.join(self.tmp, "other")
        os.makedirs(folder2)
        db = Database(self.db_path)
        fid = db.get_or_add_folder(folder2)
        db.close()
        alert = self.store.add("file got .locked", change_count=1, folder_id=fid, bad_extension=True)
        self.assertEqual(alert["level"], "Critical")

    def test_same_attack_gives_one_alert(self):
        self.store.add("burst 1", change_count=15)
        self.store.add("burst 2", change_count=45)
        alerts = self.store.all()
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0]["change_count"], 45)
        self.assertEqual(alerts[0]["level"], "Critical")

    def test_history_survives_restart(self):
        self.store.add("before restart", change_count=30)
        new_store = AlertStore(self.db_path, self.watched, self.log_file)
        self.assertEqual(new_store.latest()["reason"], "before restart")

    def test_alert_with_files(self):
        db = Database(self.db_path)
        fid = db.get_or_add_folder(self.watched)
        ids = db.log_events([(fid, os.path.join(self.watched, f"f{i}.txt"), "modified")
                             for i in range(3)])
        db.close()
        alert = self.store.add("3 files", change_count=3, folder_id=fid, event_ids=ids)
        files = self.store.get(alert["id"])["files"]
        self.assertEqual([f["file_name"] for f in files], ["f0.txt", "f1.txt", "f2.txt"])

    # A5 ---------------------------------------------------------------
    def test_log_line_for_every_alert(self):
        self.store.add("logged alert", change_count=22)
        for handler in self.store.log.handlers:
            handler.flush()
        with open(self.log_file, encoding="utf-8") as f:
            text = f.read()
        self.assertIn("ALERT NEW", text)
        self.assertIn("logged alert", text)

    # A6 ---------------------------------------------------------------
    def test_acknowledge(self):
        alert = self.store.add("ack me", change_count=22)
        self.assertEqual(self.store.open_count(), 1)
        self.assertTrue(self.store.acknowledge(alert["id"]))
        self.assertEqual(self.store.get(alert["id"])["status"], "acknowledged")
        self.assertEqual(self.store.open_count(), 0)
        self.assertFalse(self.store.acknowledge(9999))

    # A4 ---------------------------------------------------------------
    def test_damaged_database_gives_clear_message(self):
        bad = os.path.join(self.tmp, "broken.db")
        with open(bad, "wb") as f:
            f.write(b"this is not a database" * 100)
        store = AlertStore(bad, self.watched, self.log_file)
        self.assertEqual(store.all(), [])          # no crash
        self.assertIsNone(store.add("x", 30))     # no crash
        self.assertIn("could not be read", store.error)

    def test_safe_read(self):
        def broken():
            raise DataError("The data is busy right now.")
        data, error = safe_read(broken, default=[])
        self.assertEqual(data, [])
        self.assertEqual(error, "The data is busy right now.")

    # A1 (Oche's database) ---------------------------------------------
    def test_wal_mode_and_tables(self):
        db = Database(self.db_path)
        mode = db.conn.execute("PRAGMA journal_mode").fetchone()[0]
        tables = {r[0] for r in db.conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        db.close()
        self.assertEqual(mode, "wal")
        self.assertTrue({"watched_folder", "file_event", "alert", "alert_event", "setting"} <= tables)


if __name__ == "__main__":
    unittest.main()