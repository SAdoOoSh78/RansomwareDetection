import os
import sqlite3
from pathlib import Path

SCHEMA_FILE = Path(__file__).with_name("schema.sql")

# database is kept outside the watched folders
DEFAULT_DB_PATH = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "RansomwareEarlyWarning" / "rews.db"

# min and max for each number setting
NUMBER_LIMITS = {
    "time_window_seconds": (1, 300),
    "warning_limit": (1, 10_000),
    "critical_limit": (2, 20_000),
}
DEFAULTS = {
    "time_window_seconds": 5,
    "warning_limit": 20,
    "critical_limit": 40,
    "bad_extensions": [".locked", ".encrypted", ".crypt"],
}


class SettingsError(ValueError):
    pass


class Database:
    def __init__(self, path=DEFAULT_DB_PATH):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path), timeout=5, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.execute("PRAGMA journal_mode = WAL")  # monitor and dashboard can use it at the same time
        self.conn.execute("PRAGMA busy_timeout = 5000")
        with self.conn:
            self.conn.executescript(SCHEMA_FILE.read_text(encoding="utf-8"))

    # settings

    def get_settings(self):
        rows = self.conn.execute(
            "SELECT setting_key, setting_value FROM setting WHERE folder_id IS NULL"
        ).fetchall()
        settings = dict(DEFAULTS)
        for r in rows:
            key, value = r["setting_key"], r["setting_value"]
            if key == "bad_extensions":
                settings[key] = [e for e in value.split(",") if e]
            elif key in NUMBER_LIMITS:
                settings[key] = int(value)
        return settings

    @staticmethod
    def validate(form):
        clean = {}
        labels = {
            "time_window_seconds": "Time window",
            "warning_limit": "Warning limit",
            "critical_limit": "Critical limit",
        }
        for key, (low, high) in NUMBER_LIMITS.items():
            raw = str(form.get(key, "")).strip()
            if not raw.isdigit():
                raise SettingsError(f"{labels[key]} must be a whole number.")
            value = int(raw)
            if not low <= value <= high:
                raise SettingsError(f"{labels[key]} must be between {low} and {high}.")
            clean[key] = value

        if clean["critical_limit"] <= clean["warning_limit"]:
            raise SettingsError("Critical limit must be higher than the warning limit.")

        extensions = []
        for part in str(form.get("bad_extensions", "")).split(","):
            ext = part.strip().lower()
            if not ext:
                continue
            ext = ext if ext.startswith(".") else "." + ext
            if not ext[1:].replace("_", "").replace("-", "").isalnum() or len(ext) > 20:
                raise SettingsError(f'"{part.strip()}" is not a valid file extension.')
            if ext not in extensions:
                extensions.append(ext)
        if not extensions:
            raise SettingsError("Add at least one bad extension.")
        clean["bad_extensions"] = extensions
        return clean

    def save_settings(self, form):
        clean = self.validate(form)
        with self.conn:
            for key, value in clean.items():
                stored = ",".join(value) if key == "bad_extensions" else str(value)
                self.conn.execute(
                    """UPDATE setting SET setting_value = ?, updated_at = datetime('now')
                       WHERE setting_key = ? AND folder_id IS NULL""",
                    (stored, key),
                )
        return clean

    def reset_settings(self):
        defaults = dict(DEFAULTS, bad_extensions=",".join(DEFAULTS["bad_extensions"]))
        return self.save_settings(defaults)

    # folders, events and alerts

    def add_folder(self, path, label=None, user_id=1):
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO watched_folder (user_id, path, label) VALUES (?, ?, ?)",
                (user_id, path, label),
            )
        return cur.lastrowid

    def get_folders(self):
        # every folder with its last file change
        return self.conn.execute(
            """SELECT f.id, f.path, f.label, f.status, f.added_at,
                      (SELECT MAX(e.occurred_at) FROM file_event e WHERE e.folder_id = f.id) AS last_event
               FROM watched_folder f
               ORDER BY f.added_at, f.id"""
        ).fetchall()

    def get_folder(self, folder_id):
        return self.conn.execute("SELECT * FROM watched_folder WHERE id = ?", (folder_id,)).fetchone()

    def set_folder_status(self, folder_id, status):
        with self.conn:
            cur = self.conn.execute(
                "UPDATE watched_folder SET status = ? WHERE id = ?", (status, folder_id)
            )
        return cur.rowcount == 1

    def remove_folder(self, folder_id):
        # also removes its events and alerts (ON DELETE CASCADE)
        with self.conn:
            cur = self.conn.execute("DELETE FROM watched_folder WHERE id = ?", (folder_id,))
        return cur.rowcount == 1

    def get_recent_events(self, limit=20):
        return self.conn.execute(
            """SELECT e.id, e.file_name, e.event_type, e.occurred_at, f.path AS folder
               FROM file_event e JOIN watched_folder f ON f.id = e.folder_id
               ORDER BY e.occurred_at DESC, e.id DESC LIMIT ?""",
            (limit,),
        ).fetchall()

    def get_alerts(self, limit=20):
        return self.conn.execute(
            """SELECT a.id, a.level, a.reason, a.change_count, a.window_seconds,
                      a.status, a.created_at, f.path AS folder
               FROM alert a LEFT JOIN watched_folder f ON f.id = a.folder_id
               ORDER BY a.created_at DESC, a.id DESC LIMIT ?""",
            (limit,),
        ).fetchall()

    def log_event(self, folder_id, file_path, event_type):
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO file_event (folder_id, file_path, file_name, event_type) VALUES (?, ?, ?, ?)",
                (folder_id, file_path, Path(file_path).name, event_type),
            )
        return cur.lastrowid

    def recent_events(self, folder_id):
        window = self.get_settings()["time_window_seconds"]
        return self.conn.execute(
            """SELECT * FROM file_event WHERE folder_id = ?
               AND occurred_at >= strftime('%Y-%m-%d %H:%M:%f', 'now', ?)""",
            (folder_id, f"-{window} seconds"),
        ).fetchall()

    def add_alert(self, folder_id, level, reason, event_ids, window_seconds):
        with self.conn:
            cur = self.conn.execute(
                """INSERT INTO alert (folder_id, level, reason, change_count, window_seconds)
                   VALUES (?, ?, ?, ?, ?)""",
                (folder_id, level, reason, len(event_ids), window_seconds),
            )
            self.conn.executemany(
                "INSERT INTO alert_event (alert_id, event_id) VALUES (?, ?)",
                [(cur.lastrowid, e) for e in event_ids],
            )
        return cur.lastrowid

    def close(self):
        self.conn.close()
