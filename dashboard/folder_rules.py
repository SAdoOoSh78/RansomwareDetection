import os
from pathlib import Path

from database import DEFAULT_DB_PATH

PROJECT_DIR = Path(__file__).resolve().parent.parent


def _norm(path):
    return os.path.normcase(os.path.realpath(path))


def _inside(child, parent):
    # True if child is parent or somewhere below it
    try:
        return os.path.commonpath([child, parent]) == parent
    except ValueError:  # different drives on Windows
        return False


def _blocked_folders():
    home = Path.home()
    blocked = {
        "system": [
            os.environ.get("SystemRoot", r"C:\Windows"),
            os.environ.get("ProgramFiles", r"C:\Program Files"),
            os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
            os.environ.get("ProgramData", r"C:\ProgramData"),
            str(home / "AppData"),
            "/bin", "/boot", "/etc", "/lib", "/proc", "/sys", "/usr", "/var",
            "/System", "/Library", "/Applications",
        ],
        "app": [str(DEFAULT_DB_PATH.parent), str(PROJECT_DIR)],
    }
    return {kind: [_norm(p) for p in paths] for kind, paths in blocked.items()}


def check_folder(path, existing_paths=()):
    # returns (path, None) if OK, or (None, reason) if not
    path = (path or "").strip().strip('"')
    if not path:
        return None, "Choose a folder first."

    if not os.path.exists(path):
        return None, "This folder does not exist. Check the path and try again."
    if not os.path.isdir(path):
        return None, "This is a file, not a folder."

    clean = os.path.realpath(path)
    norm = _norm(clean)

    if os.path.dirname(norm) == norm:
        return None, "A whole drive is too big to watch. Choose a folder inside it."
    if norm == _norm(Path.home()):
        return None, "Your whole user folder is too big to watch. Choose a folder inside it, such as Documents."

    blocked = _blocked_folders()
    for folder in blocked["system"]:
        if _inside(norm, folder):
            return None, "This is a system folder. Watching it would cause many false warnings."
    for folder in blocked["app"]:
        if _inside(norm, folder) or _inside(folder, norm):
            return None, "This folder holds the app's own files, so it cannot be watched."

    if not os.access(clean, os.R_OK):
        return None, "The app is not allowed to read this folder."
    try:
        os.listdir(clean)
    except OSError:
        return None, "The app is not allowed to read this folder."

    for other in existing_paths:
        other_norm = _norm(other)
        if norm == other_norm:
            return None, "This folder is already being watched."
        if _inside(norm, other_norm):
            return None, f"This folder is inside a folder you already watch ({other})."
        if _inside(other_norm, norm):
            return None, f"This folder contains a folder you already watch ({other}). Withdraw that one first."

    return clean, None


def is_readable(path):
    try:
        return os.path.isdir(path) and os.access(path, os.R_OK) and os.listdir(path) is not None
    except OSError:
        return False
