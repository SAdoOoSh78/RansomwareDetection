"""
Load test for the database  (A7 - Owner: Ammar)

Checks that the database stays fast and does not lock up during an attack:
  1. 10,000 file events saved (a big folder)
  2. a burst of 500+ changes at once, written by several threads,
     while the dashboard reads at the same time (WAL mode)
  3. reading the newest events and alerts stays fast

Run from the project folder:
    python alerts/load_test.py

It uses a temporary database, so your real data is not touched.
"""

import os
import shutil
import sys
import tempfile
import threading
import time

# Use the project folder (not this folder) to find the modules
sys.path[0] = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

from alerts.alerts import AlertStore  # noqa: E402
from alerts.alert_db import AlertDatabase as Database, DataError  # noqa: E402

BIG_FOLDER_EVENTS = 10_000
BURST_THREADS = 5
BURST_PER_THREAD = 120          # 5 x 120 = 600 changes at once
MAX_BURST_SECONDS = 3.0         # the whole burst must be saved within this time
MAX_READ_MS = 100               # one dashboard read must be faster than this


def check(name, ok, detail):
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}: {detail}")
    return ok


def main():
    tmp = tempfile.mkdtemp()
    db_path = os.path.join(tmp, "load.db")
    watched = os.path.join(tmp, "watched")
    os.makedirs(watched)
    results = []

    try:
        db = Database(db_path)
        folder_id = db.get_or_add_folder(watched)

        # 1. Big folder: 10,000 events in batches of 500
        print(f"1. Saving {BIG_FOLDER_EVENTS} events ...")
        start = time.perf_counter()
        for batch in range(0, BIG_FOLDER_EVENTS, 500):
            db.log_events([(folder_id, os.path.join(watched, f"file_{i}.docx"), "modified")
                           for i in range(batch, batch + 500)])
        seconds = time.perf_counter() - start
        results.append(check("10,000 events saved", True, f"{seconds:.2f} s"))

        # 2. Burst: several writers + one reader at the same time
        print(f"2. Burst of {BURST_THREADS * BURST_PER_THREAD} changes while the dashboard reads ...")
        errors, reads = [], []
        stop_reading = threading.Event()

        def writer(n):
            conn = Database(db_path)          # every thread its own connection
            try:
                for i in range(BURST_PER_THREAD):
                    conn.log_event(folder_id, os.path.join(watched, f"t{n}_{i}.locked"), "renamed")
            except DataError as error:
                errors.append(error.message)
            finally:
                conn.close()

        def reader():
            conn = Database(db_path)
            try:
                while not stop_reading.is_set():
                    t = time.perf_counter()
                    conn.latest_events(20)
                    reads.append((time.perf_counter() - t) * 1000)
                    time.sleep(0.05)
            except DataError as error:
                errors.append(error.message)
            finally:
                conn.close()

        read_thread = threading.Thread(target=reader)
        read_thread.start()
        start = time.perf_counter()
        writers = [threading.Thread(target=writer, args=(n,)) for n in range(BURST_THREADS)]
        for w in writers:
            w.start()
        for w in writers:
            w.join()
        burst_seconds = time.perf_counter() - start
        stop_reading.set()
        read_thread.join()

        total = db.conn.execute("SELECT COUNT(*) FROM file_event").fetchone()[0]
        expected = BIG_FOLDER_EVENTS + BURST_THREADS * BURST_PER_THREAD
        results.append(check("no 'database locked' errors", not errors,
                             f"{len(errors)} errors"))
        results.append(check("all events saved", total == expected, f"{total} of {expected}"))
        results.append(check("burst saved in time", burst_seconds < MAX_BURST_SECONDS,
                             f"{burst_seconds:.2f} s (max {MAX_BURST_SECONDS} s)"))
        worst = max(reads) if reads else 0
        results.append(check("dashboard reads during burst", worst < MAX_READ_MS * 5,
                             f"{len(reads)} reads, slowest {worst:.1f} ms"))

        # 3. Alerts + reading speed with a full database
        print("3. Alerts and reading speed ...")
        store = AlertStore(db_path, watched, os.path.join(tmp, "alerts.log"))
        event_ids = [r[0] for r in db.conn.execute(
            "SELECT id FROM file_event ORDER BY id DESC LIMIT 600")]
        alert = store.add("600 files changed in 5 seconds", change_count=600,
                          folder_id=folder_id, event_ids=event_ids)
        results.append(check("alert with 600 files saved", alert is not None
                             and len(store.get(alert["id"])["files"]) == 600,
                             f"level {alert['level'] if alert else '-'}"))

        t = time.perf_counter()
        db.latest_events(20)
        ms_events = (time.perf_counter() - t) * 1000
        t = time.perf_counter()
        store.all(limit=50)
        ms_alerts = (time.perf_counter() - t) * 1000
        results.append(check("read newest 20 events", ms_events < MAX_READ_MS, f"{ms_events:.1f} ms"))
        results.append(check("read alert history", ms_alerts < MAX_READ_MS, f"{ms_alerts:.1f} ms"))
        db.close()
        for handler in list(store.log.handlers):
            handler.close()
            store.log.removeHandler(handler)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    passed = sum(results)
    print(f"\nResult: {passed} of {len(results)} checks passed.")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())