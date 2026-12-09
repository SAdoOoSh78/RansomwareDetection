# run: python -m tests.test_folders

import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from flask import Flask

from dashboard import folders
from dashboard.folder_rules import check_folder
from database import DEFAULT_DB_PATH, Database

# test database and folders
# not in the temp folder, because on Windows that is in AppData
work = tempfile.mkdtemp(prefix="rews_test_", dir=Path.home())
folders.DB_PATH = os.path.join(work, "test.db")
docs = os.path.join(work, "Documents")
photos = os.path.join(work, "Photos")
inside = os.path.join(docs, "Projects")
for folder in (docs, photos, inside):
    os.makedirs(folder)
a_file = os.path.join(work, "notes.txt")
Path(a_file).write_text("hi")

# a small test app with only the Folders page
app = Flask(__name__)
app.secret_key = "test"
app.register_blueprint(folders.folders_bp)
client = app.test_client()

# folder checks
assert check_folder("")[1] == "Choose a folder first."
assert "does not exist" in check_folder(os.path.join(work, "missing"))[1]
assert "file, not a folder" in check_folder(a_file)[1]
assert "whole drive" in check_folder(os.path.abspath(os.sep))[1]
assert "user folder" in check_folder(str(Path.home()))[1]
assert "app's own files" in check_folder(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))[1]
assert check_folder(docs)[1] is None
assert "already being watched" in check_folder(docs, [docs])[1]
assert "inside a folder you already watch" in check_folder(inside, [docs])[1]
assert "contains a folder you already watch" in check_folder(docs, [inside])[1]

# give permission
page = client.get("/folders")
assert page.status_code == 200 and b"No folders yet" in page.data
r = client.post("/folders/add", data={"path": docs, "label": "Documents"}, follow_redirects=True)
assert b"Permission given" in r.data and b"Watching" in r.data

r = client.post("/folders/add", data={"path": os.path.join(work, "missing")}, follow_redirects=True)
assert b"does not exist" in r.data

r = client.post("/folders/add", data={"path": inside}, follow_redirects=True)
assert b"inside a folder you already watch" in r.data

client.post("/folders/add", data={"path": photos}, follow_redirects=True)
db = Database(folders.DB_PATH)
rows = {row["path"]: row for row in db.get_folders()}
assert len(rows) == 2 and rows[os.path.realpath(docs)]["status"] == "active"
docs_id = rows[os.path.realpath(docs)]["id"]
photos_id = rows[os.path.realpath(photos)]["id"]

# last event, pause, resume, withdraw
db.log_event(docs_id, os.path.join(docs, "report.docx"), "modified")
page = client.get("/folders")
assert b"No changes yet" in page.data  # Photos has none
assert db.get_folders()[0]["last_event"] is not None

r = client.post(f"/folders/{docs_id}/pause", follow_redirects=True)
assert b"Paused" in r.data and db.get_folder(docs_id)["status"] == "paused"
r = client.post(f"/folders/{docs_id}/resume", follow_redirects=True)
assert b"Resumed" in r.data and db.get_folder(docs_id)["status"] == "active"

r = client.post(f"/folders/{docs_id}/withdraw", follow_redirects=True)
assert b"Permission withdrawn" in r.data and db.get_folder(docs_id) is None
assert db.conn.execute("SELECT COUNT(*) FROM file_event").fetchone()[0] == 0  # events removed too

# a deleted folder shows as unreadable
shutil.rmtree(photos)
page = client.get("/folders")
assert b"Cannot read" in page.data and db.get_folder(photos_id)["status"] == "unreadable"
r = client.post(f"/folders/{photos_id}/resume", follow_redirects=True)
assert b"Cannot resume" in r.data

# it comes back when the folder exists again
os.makedirs(photos)
client.get("/folders")
assert db.get_folder(photos_id)["status"] == "active"

# unknown folder or action
assert b"no longer exists" in client.post("/folders/999/pause", follow_redirects=True).data
assert b"Unknown action" in client.post(f"/folders/{photos_id}/explode", follow_redirects=True).data

# names are shown as text, not run as code
client.post("/folders/add", data={"path": docs, "label": "<script>alert(1)</script>"}, follow_redirects=True)
page = client.get("/folders")
assert b"<script>alert(1)</script>" not in page.data and b"&lt;script&gt;" in page.data

db.close()
shutil.rmtree(work, ignore_errors=True)
print("All tests passed")
