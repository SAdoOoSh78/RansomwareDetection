"""
Detection module - Ransomware Early Warning System.
Owner: Saeed.
Counts how many distinct files changed in a sliding time window and checks for
ransomware file extensions, then decides a level and explains WHY.
"""

import time

BAD_EXTENSIONS = (".encrypted", ".locked", ".crypt", ".crypto", ".enc")


class Detector:
    def __init__(self, window_seconds, warning_limit, critical_limit,
                 bad_extensions=BAD_EXTENSIONS):
        self.window_seconds = window_seconds
        self.warning_limit = warning_limit
        self.critical_limit = critical_limit
        self.bad_extensions = bad_extensions
        self.events = []

    def add_event(self, event):
        self.events.append(event)

    def _has_bad_extension(self):
        for e in self.events:
            if e["path"].lower().endswith(self.bad_extensions):
                return True
        return False

    def _build_reason(self, count, bad_ext):
        parts = []
        if count >= self.warning_limit:
            parts.append(
                f"{count} files changed within {self.window_seconds} seconds "
                f"(limit is {self.warning_limit})"
            )
        if bad_ext:
            parts.append("a ransomware file type was detected (e.g. .encrypted / .locked)")
        if not parts:
            return "no suspicious activity"
        return "; ".join(parts)

    def evaluate(self):
        now = time.time()
        cutoff = now - self.window_seconds
        self.events = [e for e in self.events if e["timestamp"] > cutoff]

        # S8: count each FILE once, not each event. On Windows one saved file
        # fires created + modified; counting distinct paths stops that from
        # doubling the number and causing false alarms.
        count = len(set(e["path"] for e in self.events))

        if count >= self.critical_limit:
            level = "critical"
        elif count >= self.warning_limit:
            level = "warning"
        else:
            level = "none"

        bad_ext = self._has_bad_extension()
        if bad_ext and level == "none":
            level = "warning"

        reason = self._build_reason(count, bad_ext)

        return {
            "level": level,
            "count": count,
            "window_seconds": self.window_seconds,
            "bad_extension": bad_ext,
            "reason": reason,
        }


if __name__ == "__main__":
    d = Detector(window_seconds=10, warning_limit=20, critical_limit=50)
    # same file fires twice (created + modified) - should count as ONE
    d.add_event({"path": "a.docx", "event_type": "created",  "timestamp": time.time()})
    d.add_event({"path": "a.docx", "event_type": "modified", "timestamp": time.time()})
    print(d.evaluate())   # count should be 1, not 2