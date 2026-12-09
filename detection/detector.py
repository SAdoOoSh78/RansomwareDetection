"""
Detection module - Ransomware Early Warning System.
Owner: Saeed.
Counts file-change events in a sliding time window and checks for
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
        # S4: a plain-language explanation of WHY the warning fired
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

        count = len(self.events)

        if count >= self.critical_limit:
            level = "critical"
        elif count >= self.warning_limit:
            level = "warning"
        else:
            level = "none"

        # S3: a single bad extension is enough to warn
        bad_ext = self._has_bad_extension()
        if bad_ext and level == "none":
            level = "warning"

        # S4: explain why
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
    d.add_event({"path": "report.docx",      "event_type": "modified", "timestamp": time.time()})
    d.add_event({"path": "secret.encrypted", "event_type": "created",  "timestamp": time.time()})
    print(d.evaluate())