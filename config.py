"""
Central settings for the Ransomware Early Warning System.

Change the values here instead of editing them in many files.
The dashboard settings page can later update these at run time.
"""

import os

# Folder that the system watches. Created automatically if missing.
WATCHED_FOLDER = os.path.join(os.path.dirname(__file__), "watched")

# --- Detection rule (Saeed) ---
# The live limits (time window, warning/critical limit, bad extensions) are
# stored in the database and changed on the dashboard's Settings page
# (see database.py DEFAULTS). detection/runner.py reads them every second.
# WINDOW_SECONDS is only a fallback for alerts saved without a window.
WINDOW_SECONDS = 5

# Temp / system files we ignore, so we do not raise false alarms.
IGNORE_SUFFIXES = {".tmp", ".swp", ".part", "~"}
IGNORE_NAMES = {".DS_Store", "Thumbs.db"}

# --- Web dashboard (Oche) ---
HOST = "127.0.0.1"
PORT = 5000

# --- Alerts / logging (Ammar) ---
# Alerts are saved in the SQLite database (see database.py), outside the
# watched folders. The log file is saved next to the database.
MAX_HISTORY = 200          # keep the newest 200 alerts
ALERT_MERGE_SECONDS = 30   # same folder within 30 s = same attack = one alert
