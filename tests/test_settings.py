# run: python -m tests.test_settings

import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from flask import Flask

from dashboard import settings_page
from database import Database

# test database
work = tempfile.mkdtemp(prefix="rews_test_", dir=Path.home())
settings_page.DB_PATH = os.path.join(work, "test.db")

app = Flask(__name__)
app.secret_key = "test"
app.register_blueprint(settings_page.settings_bp)
client = app.test_client()


def current():
    db = Database(settings_page.DB_PATH)
    try:
        return db.get_settings()
    finally:
        db.close()


def save(**form):
    form.setdefault("action", "save")
    return client.post("/settings", data=form, follow_redirects=True)


good = {"time_window_seconds": "8", "warning_limit": "25", "critical_limit": "50",
        "bad_extensions": ".locked, wncry"}

# page shows the recommended values
page = client.get("/settings")
assert page.status_code == 200
assert b"Recommended: 5" in page.data and b"Recommended: 20" in page.data and b"Recommended: 40" in page.data
assert current()["warning_limit"] == 20

# save valid values
r = save(**good)
assert b"Settings saved" in r.data
s = current()
assert s["time_window_seconds"] == 8 and s["warning_limit"] == 25 and s["critical_limit"] == 50
assert s["bad_extensions"] == [".locked", ".wncry"]

# only numbers in the valid range
bad_forms = [
    (dict(good, time_window_seconds="0"), b"between 1 and 300"),
    (dict(good, time_window_seconds="999"), b"between 1 and 300"),
    (dict(good, warning_limit="abc"), b"whole number"),
    (dict(good, warning_limit="-5"), b"whole number"),
    (dict(good, warning_limit="2.5"), b"whole number"),
    (dict(good, critical_limit="20", warning_limit="30"), b"higher than the warning limit"),
    (dict(good, bad_extensions=""), b"at least one bad extension"),
    (dict(good, bad_extensions="<script>"), b"not a valid file extension"),
]
for form, message in bad_forms:
    r = client.post("/settings", data=dict(form, action="save"))
    assert r.status_code == 400 and message in r.data, (form, r.data[:300])
    assert b"<script>" not in r.data  # typed text is shown as text
assert current()["warning_limit"] == 25  # nothing changed

# reset
r = client.post("/settings", data={"action": "reset"}, follow_redirects=True)
assert b"reset to the recommended values" in r.data
assert current()["warning_limit"] == 20 and current()["time_window_seconds"] == 5

shutil.rmtree(work, ignore_errors=True)
print("All tests passed")
