"""
Alerts + logging  (Owner: Ammar)

A3: create an alert with a level, a reason, the change count, the window and
    the time; save it in the SQLite database and keep the history.
A4: when the data cannot be read, show a clear message instead of an error.
A5: write a log line for every alert in a log file.
A6: mark an alert as acknowledged (open / acknowledged).

Oche's database.py is not changed. The extra database functions are in
alerts/alert_db.py.

Same names as before, so the detector and the dashboard keep working:
    detector  -> alert_store.add(reason=..., change_count=...)
    dashboard -> alert_store.all(), alert_store.latest()
New, optional:
    alert_store.add(..., level=..., folder_id=..., event_ids=..., bad_extension=True)
    alert_store.since(alert_id), alert_store.get(alert_id)
    alert_store.acknowledge(alert_id), alert_store.acknowledge_all()
    alert_store.open_count(), alert_store.error
"""

import logging
import os
import threading
from logging.handlers import RotatingFileHandler

import config
from database import DEFAULT_DB_PATH
from alerts.alert_db import AlertDatabase, DataError, friendly_error

# Settings from config.py, with a safe default when a value is missing
MAX_HISTORY = getattr(config, "MAX_HISTORY", 200)
MERGE_SECONDS = getattr(config, "ALERT_MERGE_SECONDS", 30)
LOG_FILE = getattr(config, "ALERT_LOG_FILE", os.path.join(os.path.dirname(str(DEFAULT_DB_PATH)), "alerts.log"))

LEVEL_ORDER = {"Warning": 1, "Critical": 2}


def _make_logger(log_file):
    """
    A5: our own logger that writes one line per alert.
    The file is max 1 MB; then it starts a new file and keeps 3 old ones.
    """
    logger = logging.getLogger("rews.alerts")
    logger.setLevel(logging.INFO)
    logger.propagate = False  # do not mix with the Flask log
    if not logger.handlers:
        try:
            os.makedirs(os.path.dirname(os.path.abspath(log_file)), exist_ok=True)
            handler = RotatingFileHandler(
                log_file, maxBytes=1_000_000, backupCount=3, encoding="utf-8"
            )
        except OSError:
            handler = logging.StreamHandler()  # no log file possible: print instead
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
        logger.addHandler(handler)
    return logger


class AlertStore:
    def __init__(self, db_path=DEFAULT_DB_PATH, default_folder=None, log_file=LOG_FILE):
        self.db_path = db_path
        self.default_folder = default_folder or getattr(config, "WATCHED_FOLDER", None)
        self.log = _make_logger(log_file)
        self.error = None            # A4: last clear error message (None = all fine)
        self._lock = threading.Lock()  # one alert at a time, so merging stays correct

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    def _open(self):
        """A new connection for every call: safe when several threads use the store."""
        return AlertDatabase(self.db_path)

    def _fail(self, error, what):
        """A4: remember a clear message for the dashboard and log the details."""
        clear = friendly_error(error)
        self.error = clear.message
        self.log.error("%s failed: %s (%s)", what, clear.message, clear.cause or error)
        return clear

    def _level(self, db, change_count, level, bad_extension):
        """Decide the level when the detector did not give one."""
        if level in LEVEL_ORDER:
            return level
        if bad_extension:
            return "Critical"
        critical = db.settings()["critical_limit"]
        return "Critical" if change_count >= critical else "Warning"

    # ------------------------------------------------------------------
    # A3: create an alert
    # ------------------------------------------------------------------
    def add(self, reason, change_count=0, level=None, window_seconds=None,
            folder_id=None, event_ids=None, bad_extension=False):
        """
        Create and save an alert. Returns the alert as a dict (or None on error).

        When the same folder already had an alert in the last MERGE_SECONDS,
        that alert is updated instead (one attack = one alert, not hundreds).
        """
        event_ids = list(event_ids or [])
        if window_seconds is None:
            window_seconds = getattr(config, "WINDOW_SECONDS", 5)
        reason = (reason or "Unusual file activity").strip()

        with self._lock:
            try:
                db = self._open()
            except DataError as error:
                self._fail(error, "Opening the database")
                return None
            try:
                if folder_id is None:
                    folder_id = db.get_or_add_folder(self.default_folder)
                level = self._level(db, change_count, level, bad_extension)

                last = db.get_last_alert(folder_id)
                if last and last["age_seconds"] is not None and last["age_seconds"] < MERGE_SECONDS:
                    # Same attack: keep the highest numbers and the highest level
                    if LEVEL_ORDER[last["level"]] > LEVEL_ORDER[level]:
                        level = last["level"]
                    change_count = max(change_count, last["change_count"])
                    db.update_alert(last["id"], level, reason, change_count,
                                    window_seconds, event_ids)
                    alert_id, action = last["id"], "UPDATED"
                else:
                    alert_id = db.insert_alert(folder_id, level, reason, change_count,
                                               window_seconds, event_ids)
                    action = "NEW"
                    db.delete_old_alerts(keep=MAX_HISTORY)

                alert = db.get_alert(alert_id)
                self.error = None
            except (DataError, Exception) as error:  # never crash the monitor
                self._fail(error, "Saving an alert")
                return None
            finally:
                db.close()

        # A5: one log line per alert
        self.log.warning(
            "ALERT %s #%s | %s | %s changes in %ss | folder: %s | %s",
            action, alert["id"], alert["level"], alert["change_count"],
            alert["window_seconds"], alert["folder"], alert["reason"],
        )
        print(f"[ALERT {alert['level']}] {alert['time']}  {alert['reason']}")
        return alert

    # ------------------------------------------------------------------
    # Reading (for the dashboard) - A4: never raises, returns [] / None
    # ------------------------------------------------------------------
    def _read(self, what, func, default):
        try:
            db = self._open()
        except DataError as error:
            self._fail(error, what)
            return default
        try:
            result = func(db)
            self.error = None
            return result
        except Exception as error:
            self._fail(error, what)
            return default
        finally:
            db.close()

    def all(self, limit=MAX_HISTORY, status=None):
        """Alert history, newest first. status: 'open' or 'acknowledged' (None = all)."""
        return self._read("Reading the alerts",
                          lambda db: db.get_alerts(limit=limit, status=status), [])

    def latest(self):
        alerts = self.all(limit=1)
        return alerts[0] if alerts else None

    def since(self, alert_id, limit=50):
        """Only alerts newer than alert_id (for the auto-refresh of the dashboard)."""
        return self._read("Reading new alerts",
                          lambda db: db.get_alerts(limit=limit, since_id=alert_id), [])

    def get(self, alert_id):
        """One alert with the list of its files."""
        return self._read("Reading an alert", lambda db: db.get_alert(alert_id), None)

    def open_count(self):
        """Number of alerts that the user did not acknowledge yet."""
        return len(self.all(status="open"))

    # ------------------------------------------------------------------
    # A6: acknowledge
    # ------------------------------------------------------------------
    def acknowledge(self, alert_id):
        """Mark one alert as acknowledged. Returns True when it worked."""
        def work(db):
            if not db.get_alert(alert_id):
                return False
            db.set_alert_status(alert_id, "acknowledged")
            return True

        done = self._read("Acknowledging an alert", work, False)
        if done:
            self.log.info("ACKNOWLEDGED #%s", alert_id)
        return done

    def acknowledge_all(self):
        done = self._read("Acknowledging all alerts",
                          lambda db: db.acknowledge_all() or True, False)
        if done:
            self.log.info("ACKNOWLEDGED all open alerts")
        return done