# run: python -m tests.test_live

import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from flask import Flask

from dashboard import live
from database import Database

work = tempfile.mkdtemp(prefix="rews_test_", dir=Path.home())
live.DB_PATH = os.path.join(work, "test.db")

app = Flask(__name__, template_folder=os.path.join("..", "dashboard", "templates"))
app.secret_key = "test"
app.register_blueprint(live.live_bp)
client = app.test_client()

# no data yet: clear messages
page = client.get("/live")
assert page.status_code == 200
assert b"No warnings yet" in page.data and b"No file activity yet" in page.data
assert b"live.js" in page.data
data = client.get("/api/live").get_json()
assert data == {"events": [], "warnings": [], "open_warnings": 0}

# add a folder, events and warnings
db = Database(live.DB_PATH)
folder = db.add_folder(work, "Test")
e1 = db.log_event(folder, os.path.join(work, "report.docx"), "modified")
e2 = db.log_event(folder, os.path.join(work, "<img src=x onerror=alert(1)>.locked"), "renamed")
db.add_alert(folder, "Warning", "25 files changed within 5 seconds", [e1], 5)
crit = db.add_alert(folder, "Critical", "file got .locked", [e2], 5)
db.conn.execute("UPDATE alert SET status = 'acknowledged' WHERE id = ?", (crit,))
db.conn.commit()
db.close()

data = client.get("/api/live").get_json()
assert len(data["events"]) == 2 and len(data["warnings"]) == 2
assert data["open_warnings"] == 1
assert data["events"][0]["folder"] == work

# colour and a text label for every level and status
page = client.get("/live").data
assert "⚠ Warning".encode() in page and "⛔ Critical".encode() in page
assert "● Open".encode() in page and "✓ Acknowledged".encode() in page

# file names are shown as text, never run as code
assert b"<img src=x" not in page and b"&lt;img src=x" in page

# a broken database gives a clear message, not a crash
live.DB_PATH = os.path.join(work, "not_a_folder", "x", "test.db")
Path(os.path.join(work, "not_a_folder")).write_text("this is a file")
r = client.get("/api/live")
assert r.status_code == 503 and "could not be read" in r.get_json()["error"]

shutil.rmtree(work, ignore_errors=True)
print("All tests passed")
