from pathlib import Path
from database import Database

folder = Path(__file__).resolve().parent / "RansomwareTest"

db = Database("monitor_test.db")

try:
    db.add_folder(str(folder), "RansomwareTest")
    print("Test folder added successfully")

finally:
    db.close()