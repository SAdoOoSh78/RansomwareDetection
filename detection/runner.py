"""
Detection runner - connects the detector to the live pipeline.  (Owner: Saeed)

    monitoring/service.py  writes file_event rows into the database
    detection/runner.py    reads them every second, runs the Detector per folder
    alerts/alerts.py       saves the alert (and merges repeats of the same attack)

detector.py itself is not changed: this file only feeds it.
"""

import time

from database import DEFAULT_DB_PATH, Database
from detection.detector import Detector

LEVELS = {"warning": "Warning", "critical": "Critical"}


def run_once(db, alert_store, settings):
    """One detection cycle over all active folders. Returns the alerts it raised."""
    raised = []
    for folder in db.get_folders():
        if folder["status"] != "active":
            continue

        rows = db.recent_events(folder["id"])
        detector = Detector(
            window_seconds=settings["time_window_seconds"],
            warning_limit=settings["warning_limit"],
            critical_limit=settings["critical_limit"],
            bad_extensions=tuple(settings["bad_extensions"]),
        )
        # recent_events() already keeps only rows inside the window,
        # so every row counts as "now" for the detector.
        for r in rows:
            detector.add_event({
                "path": r["file_path"],
                "event_type": r["event_type"],
                "timestamp": time.time(),
            })

        result = detector.evaluate()
        if result["level"] == "none":
            continue

        alert = alert_store.add(
            reason=result["reason"],
            change_count=result["count"],
            level=LEVELS[result["level"]],
            window_seconds=settings["time_window_seconds"],
            folder_id=folder["id"],
            event_ids=[r["id"] for r in rows],
            bad_extension=result["bad_extension"],
        )
        raised.append(alert)
    return raised


def run_detection(alert_store, db_path=DEFAULT_DB_PATH, interval=1.0, once=False):
    """Run a detection cycle every `interval` seconds. once=True runs one cycle (for tests)."""
    db = Database(db_path)
    try:
        while True:
            try:
                # read the settings every cycle, so changes on the dashboard apply at once
                run_once(db, alert_store, db.get_settings())
            except Exception as error:  # never stop detecting because of one bad cycle
                print(f"Detection error: {error}")
            if once:
                return
            time.sleep(interval)
    finally:
        db.close()
