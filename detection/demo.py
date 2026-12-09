"""
Live test harness for the detector (Owner: Saeed).
NOT the production watcher (that's Fady's component) - this just proves
the detector reacts to REAL file changes and pins the event format.
"""

import time
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

from detector import Detector      # imports your class (its test block does NOT run on import)

# small limits so you can trigger it by hand
detector = Detector(window_seconds=30, warning_limit=3, critical_limit=6)


class FeedDetector(FileSystemEventHandler):
    def on_any_event(self, event):
        if event.is_directory:
            return                              # ignore folder-level noise

        # a rename/move puts the NEW name in dest_path; everything else uses src_path
        path = getattr(event, "dest_path", "") or event.src_path

        # TEMP debug - shows the exact path being checked (remove once it works)
        print("DEBUG path:", repr(path), "| event:", event.event_type)

        # --- THE TRANSLATOR: watchdog object -> your detector's dict ---
        change = {
            "path": path,                       # which file (new name if renamed)
            "event_type": event.event_type,     # created / modified / deleted / moved
            "timestamp": time.time(),           # the missing field - stamp it NOW
        }

        detector.add_event(change)              # feed your detector
        print(detector.evaluate())              # decide + show the level


WATCH_FOLDER = r"C:\Users\seed7\Desktop\test_watch"   # <-- the folder you poke at

observer = Observer()
observer.schedule(FeedDetector(), WATCH_FOLDER, recursive=True)
observer.start()
print(f"Watching {WATCH_FOLDER} ... press Ctrl+C to stop")

try:
    while True:
        time.sleep(1)
except KeyboardInterrupt:
    observer.stop()
observer.join()