"""
Detection module — Ransomware Early Warning System.
Owner: Saeed.
Counts file-change events in a sliding time window and decides
whether the activity is normal, a warning, or critical.
"""

import time


class Detector:
    def __init__(self, window_seconds, warning_limit, critical_limit):
        # runs once when the detector is created — stores its settings
        self.window_seconds = window_seconds      # how far back we look
        self.warning_limit = warning_limit        # count that means "warning"
        self.critical_limit = critical_limit      # count that means "critical"
        self.events = []                          # the sliding window (starts empty)

    def add_event(self, event):
        # Fady's watcher calls this once per file change
        self.events.append(event)

    def evaluate(self):
        # the core: slide the window, count, decide
        now = time.time()
        cutoff = now - self.window_seconds
        self.events = [e for e in self.events if e["timestamp"] > cutoff]

        count = len(self.events)

        if count >= self.critical_limit:
            level = "critical"
        elif count >= self.warning_limit:
            level = "warning"
        else:
            level = "none"

        return {
            "level": level,
            "count": count,
            "window_seconds": self.window_seconds,
        }


if __name__ == "__main__":
    d = Detector(window_seconds=10, warning_limit=20, critical_limit=50)
    for i in range(55):                           # pretend 55 files just changed
        d.add_event({"path": f"file{i}.docx",
                     "event_type": "modified",
                     "timestamp": time.time()})
    print(d.evaluate())