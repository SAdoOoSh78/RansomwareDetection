"""
Ransomware Early Warning System - entry point.

This file wires the four parts together:

    monitoring (Fady) -> detection (Saeed) -> alerts (Ammar) -> dashboard (Oche)

Run it with:  python app.py
Then open http://127.0.0.1:5000
"""

import os
import threading

import config
from alerts.alerts import AlertStore
from dashboard.web import create_app
from database import DEFAULT_DB_PATH, Database
from detection.runner import run_detection
from monitoring import service


def ensure_default_folder(db_path=DEFAULT_DB_PATH):
    """Make sure config.WATCHED_FOLDER exists on disk and is registered in the database."""
    folder = os.path.abspath(config.WATCHED_FOLDER)
    os.makedirs(folder, exist_ok=True)

    db = Database(db_path)
    try:
        for row in db.get_folders():
            if os.path.normcase(row["path"]) == os.path.normcase(folder):
                # it was missing before we created it: watch it again
                if row["status"] == "unreadable":
                    db.set_folder_status(row["id"], "active")
                return row["id"]
        return db.add_folder(folder, os.path.basename(folder))
    finally:
        db.close()


def main():
    ensure_default_folder()
    alert_store = AlertStore()

    # monitoring writes file events into the database ...
    threading.Thread(target=service.main, daemon=True).start()
    # ... and detection reads them every second and raises alerts
    threading.Thread(target=run_detection, args=(alert_store,), daemon=True).start()

    print(f"Watching folder: {os.path.abspath(config.WATCHED_FOLDER)}")
    print(f"Dashboard: http://{config.HOST}:{config.PORT}")

    # the dashboard blocks until you stop the app (Ctrl+C)
    app = create_app(alert_store)
    app.run(host=config.HOST, port=config.PORT, debug=False, use_reloader=False)


if __name__ == "__main__":
    main()
