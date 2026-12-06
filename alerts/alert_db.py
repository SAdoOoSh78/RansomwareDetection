"""
Database functions for the alert system  (Owner: Ammar)

Oche's database.py (Database class + schema.sql) stays exactly as it is.
This file only ADDS what the alert system and the dashboard need on top of it:

A2: read functions (alert history, one alert with its files, newest events),
    saving many events at once, and the heartbeat check.
A4: a clear message instead of a technical error when data cannot be read.
A6: mark an alert as acknowledged.
"""

import os
import sqlite3
from pathlib import Path

from database import DEFAULT_DB_PATH, Database

# Clear messages for the user (A4)
MSG_BUSY = "The data is busy right now. The page will try again in a few seconds."
MSG_DAMAGED = "The saved data could not be read. The database file may be damaged."
MSG_NO_ACCESS = "The program cannot open its data folder. Check that you have access to it."


class DataError(Exception):
    """A database problem with a message that is safe to show on the dashboard."""

    def __init__(self, message, cause=None):
        super().__init__(message)
        self.message = message
        self.cause = cause


def friendly_error(error):
    """Turn a technical sqlite3/OS error into a clear message (A4)."""
    if isinstance(error, DataError):
        return error
    text = str(error).lower()
    if "locked" in text or "busy" in text:
        return DataError(MSG_BUSY, error)
    if isinstance(error, OSError):
        return DataError(MSG_NO_ACCESS, error)
    return DataError(MSG_DAMAGED, error)


def safe_read(func, default=None):
    """
    For the dashboard: run a read function and never crash (A4).

        alerts, error = safe_read(lambda: db.get_alerts(), default=[])
        if error:
            show the error text on the page
    """
    try:
        return func(), None
    except (DataError, sqlite3.Error, OSError) as error:
        return default, friendly_error(error).message


class AlertDatabase(Database):
    """Oche's Database + the extra functions for alerts (same tables, same file)."""

    def __init__(self, path=DEFAULT_DB_PATH):
        try:
            super().__init__(path)
        except (sqlite3.Error, OSError) as error:
            raise friendly_error(error) from error

    # --- small helpers: every error becomes a clear DataError (A4) ---
    def _rows(self, sql, params=()):
        try:
            return [dict(r) for r in self.conn.execute(sql, params).fetchall()]
        except sqlite3.Error as error:
            raise friendly_error(error) from error

    def _row(self, sql, params=()):
        rows = self._rows(sql, params)
        return rows[0] if rows else None

    def _write(self, sql, params=()):
        try:
            with self.conn:
                return self.conn.execute(sql, params).lastrowid
        except sqlite3.Error as error:
            raise friendly_error(error) from error

    def settings(self):
        """Oche's get_settings(), but with a clear error (A4)."""
        try:
            return self.get_settings()
        except sqlite3.Error as error:
            raise friendly_error(error) from error

    # --- folders ---
    def get_or_add_folder(self, path, label=None):
        """Id of a folder; the folder is added first if it is not saved yet."""
        path = os.path.abspath(str(path))
        row = self._row("SELECT id FROM watched_folder WHERE path = ?", (path,))
        if row:
            return row["id"]
        try:
            return self.add_folder(path, label or os.path.basename(path))
        except sqlite3.Error as error:
            raise friendly_error(error) from error

    # --- events ---
    def log_events(self, events):
        """
        Save many events in ONE transaction (much faster during an attack, Risk 2).
        events = [(folder_id, file_path, event_type), ...]  ->  list of new ids
        """
        ids = []
        try:
            with self.conn:
                for folder_id, file_path, event_type in events:
                    cur = self.conn.execute(
                        "INSERT INTO file_event (folder_id, file_path, file_name, event_type) "
                        "VALUES (?, ?, ?, ?)",
                        (folder_id, file_path, Path(file_path).name, event_type),
                    )
                    ids.append(cur.lastrowid)
        except sqlite3.Error as error:
            raise friendly_error(error) from error
        return ids

    def latest_events(self, limit=20):
        """Newest file events first, with local time (for the dashboard list)."""
        return self._rows(
            """SELECT file_event.id, file_event.file_name, file_event.file_path,
                      file_event.event_type,
                      datetime(file_event.occurred_at, 'localtime') AS time,
                      watched_folder.path AS folder
               FROM file_event
               JOIN watched_folder ON watched_folder.id = file_event.folder_id
               ORDER BY file_event.id DESC LIMIT ?""",
            (limit,),
        )

    def is_monitoring_running(self, max_age_seconds=10):
        """True when the monitor's last heartbeat is newer than max_age_seconds."""
        row = self._row(
            """SELECT 1 FROM setting
               WHERE setting_key = 'monitoring_heartbeat' AND folder_id IS NULL
               AND julianday(setting_value) > julianday('now', ?)""",
            (f"-{int(max_age_seconds)} seconds",),
        )
        return row is not None

    # --- alerts ---
    def insert_alert(self, folder_id, level, reason, change_count, window_seconds, event_ids=()):
        """Save a new alert and link its files. Returns the alert id."""
        try:
            with self.conn:
                cur = self.conn.execute(
                    """INSERT INTO alert (folder_id, level, reason, change_count, window_seconds)
                       VALUES (?, ?, ?, ?, ?)""",
                    (folder_id, level, reason, change_count, window_seconds),
                )
                self.conn.executemany(
                    "INSERT OR IGNORE INTO alert_event (alert_id, event_id) VALUES (?, ?)",
                    [(cur.lastrowid, e) for e in event_ids],
                )
        except sqlite3.Error as error:
            raise friendly_error(error) from error
        return cur.lastrowid

    def update_alert(self, alert_id, level, reason, change_count, window_seconds, event_ids=()):
        """Update an alert of the same attack (more files, maybe a higher level)."""
        try:
            with self.conn:
                self.conn.execute(
                    """UPDATE alert SET level = ?, reason = ?, change_count = ?,
                       window_seconds = ?, status = 'open' WHERE id = ?""",
                    (level, reason, change_count, window_seconds, alert_id),
                )
                self.conn.executemany(
                    "INSERT OR IGNORE INTO alert_event (alert_id, event_id) VALUES (?, ?)",
                    [(alert_id, e) for e in event_ids],
                )
        except sqlite3.Error as error:
            raise friendly_error(error) from error

    _ALERT_SELECT = """
        SELECT alert.id, alert.folder_id, alert.level, alert.reason,
               alert.change_count, alert.window_seconds, alert.status,
               alert.created_at,
               datetime(alert.created_at, 'localtime') AS time,
               (julianday('now') - julianday(alert.created_at)) * 86400 AS age_seconds,
               watched_folder.path AS folder
        FROM alert
        JOIN watched_folder ON watched_folder.id = alert.folder_id
    """

    def get_alerts(self, limit=50, since_id=0, status=None):
        """Alert history, newest first. since_id: only newer alerts. status: open / acknowledged."""
        sql = self._ALERT_SELECT + " WHERE alert.id > ?"
        params = [since_id]
        if status:
            sql += " AND alert.status = ?"
            params.append(status)
        sql += " ORDER BY alert.id DESC LIMIT ?"
        params.append(limit)
        return self._rows(sql, params)

    def get_alert(self, alert_id):
        """One alert, with the list of files that belong to it."""
        alert = self._row(self._ALERT_SELECT + " WHERE alert.id = ?", (alert_id,))
        if alert:
            alert["files"] = self._rows(
                """SELECT file_event.file_name, file_event.file_path, file_event.event_type,
                          datetime(file_event.occurred_at, 'localtime') AS time
                   FROM alert_event JOIN file_event ON file_event.id = alert_event.event_id
                   WHERE alert_event.alert_id = ? ORDER BY file_event.id""",
                (alert_id,),
            )
        return alert

    def get_last_alert(self, folder_id):
        return self._row(
            self._ALERT_SELECT + " WHERE alert.folder_id = ? ORDER BY alert.id DESC LIMIT 1",
            (folder_id,),
        )

    def set_alert_status(self, alert_id, status):
        """A6: mark an alert as 'open' (new) or 'acknowledged'."""
        if status not in ("open", "acknowledged"):
            raise ValueError("status must be open or acknowledged")
        self._write("UPDATE alert SET status = ? WHERE id = ?", (status, alert_id))

    def acknowledge_all(self):
        self._write("UPDATE alert SET status = 'acknowledged' WHERE status = 'open'")

    def delete_old_alerts(self, keep=200):
        """Keep only the newest 'keep' alerts, so the history does not grow forever."""
        try:
            with self.conn:
                self.conn.execute(
                    "DELETE FROM alert_event WHERE alert_id NOT IN "
                    "(SELECT id FROM alert ORDER BY id DESC LIMIT ?)", (keep,))
                self.conn.execute(
                    "DELETE FROM alert WHERE id NOT IN "
                    "(SELECT id FROM alert ORDER BY id DESC LIMIT ?)", (keep,))
        except sqlite3.Error as error:
            raise friendly_error(error) from error