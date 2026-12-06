import os
import sqlite3

from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for

from dashboard.folder_rules import check_folder, is_readable
from database import DEFAULT_DB_PATH, Database

DB_PATH = DEFAULT_DB_PATH

folders_bp = Blueprint("folders", __name__, template_folder="templates")


def _db():
    return Database(DB_PATH)


def _refresh_unreadable(db):
    # mark missing folders as unreadable
    for row in db.get_folders():
        readable = is_readable(row["path"])
        if not readable and row["status"] != "unreadable":
            db.set_folder_status(row["id"], "unreadable")
        elif readable and row["status"] == "unreadable":
            db.set_folder_status(row["id"], "active")


@folders_bp.route("/folders")
def list_folders():
    db = _db()
    try:
        _refresh_unreadable(db)
        folders = db.get_folders()
    finally:
        db.close()
    return render_template("folders.html", folders=folders, typed_path=request.args.get("path", ""))


@folders_bp.route("/folders/add", methods=["POST"])
def add_folder():
    typed = request.form.get("path", "")
    label = request.form.get("label", "").strip()[:50] or None
    db = _db()
    try:
        existing = [row["path"] for row in db.get_folders()]
        clean, reason = check_folder(typed, existing)
        if reason:
            flash(reason, "error")
            return redirect(url_for("folders.list_folders", path=typed))
        try:
            db.add_folder(clean, label or os.path.basename(clean))
        except sqlite3.IntegrityError:
            flash("This folder is already being watched.", "error")
            return redirect(url_for("folders.list_folders"))
    finally:
        db.close()
    flash(f"Permission given. The app now watches {clean}.", "success")
    return redirect(url_for("folders.list_folders"))


@folders_bp.route("/folders/<int:folder_id>/<action>", methods=["POST"])
def change_folder(folder_id, action):
    db = _db()
    try:
        folder = db.get_folder(folder_id)
        if folder is None:
            flash("This folder no longer exists in the list.", "error")
        elif action == "pause":
            db.set_folder_status(folder_id, "paused")
            flash(f"Paused. {folder['path']} is not watched until you resume it.", "success")
        elif action == "resume":
            if not is_readable(folder["path"]):
                db.set_folder_status(folder_id, "unreadable")
                flash("Cannot resume: the app cannot read this folder anymore.", "error")
            else:
                db.set_folder_status(folder_id, "active")
                flash(f"Resumed. {folder['path']} is watched again.", "success")
        elif action == "withdraw":
            db.remove_folder(folder_id)
            flash(f"Permission withdrawn. {folder['path']} and its saved events were removed.", "success")
        else:
            flash("Unknown action.", "error")
    finally:
        db.close()
    return redirect(url_for("folders.list_folders"))


@folders_bp.route("/folders/browse", methods=["POST"])
def browse():
    # opens the Windows folder picker
    try:
        import tkinter
        from tkinter import filedialog

        root = tkinter.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        path = filedialog.askdirectory(title="Choose a folder to watch", mustexist=True)
        root.destroy()
    except Exception:
        return jsonify({"path": "", "error": "The folder picker could not open. Paste the path instead."})
    return jsonify({"path": os.path.normpath(path) if path else ""})
