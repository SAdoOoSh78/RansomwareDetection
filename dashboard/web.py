"""
The dashboard app: home page, folders and warnings in one Flask app.

    /                          monitoring status + the open warnings
    /folders                   folders & permissions (dashboard/folders.py)
    /warnings                  warning history
    /warnings/<id>             one warning: why, what to do, which files
    /warnings/<id>/acknowledge mark one warning as seen (POST)
    /warnings/acknowledge-all  mark all open warnings as seen (POST)
    /settings                  detection limits and bad extensions
    /api/state                 the same data as JSON
"""

import os

from flask import Flask, abort, flash, jsonify, redirect, render_template, request, url_for

from dashboard.folders import folders_bp
from dashboard.monitoring_view import get_monitoring_data
from database import Database, SettingsError

NAV_ITEMS = [
    {"endpoint": "home", "label": "Dashboard"},
    {"endpoint": "folders.list_folders", "label": "Folders"},
    {"endpoint": "warnings", "label": "Warnings"},
    {"endpoint": "settings", "label": "Settings"},
]


def _local(url):
    """Only follow redirects inside this app."""
    if url and url.startswith("/") and not url.startswith("//") and "\\" not in url:
        return url
    return None


def create_app(alert_store):
    app = Flask(__name__)
    app.secret_key = os.environ.get("REWS_SECRET_KEY") or os.urandom(24)
    app.register_blueprint(folders_bp)

    @app.context_processor
    def inject_nav():
        return {"nav_items": NAV_ITEMS}

    @app.route("/")
    def home():
        return render_template(
            "home.html",
            data=get_monitoring_data(),
            alerts=alert_store.all(status="open"),
            error=alert_store.error,
        )

    @app.route("/warnings")
    def warnings():
        return render_template(
            "warnings.html",
            alerts=alert_store.all(),
            error=alert_store.error,
        )

    @app.route("/warnings/<int:alert_id>")
    def warning_detail(alert_id):
        alert = alert_store.get(alert_id)
        if alert is None:
            abort(404)
        return render_template("warning_detail.html", alert=alert)

    @app.route("/warnings/<int:alert_id>/acknowledge", methods=["POST"])
    def acknowledge(alert_id):
        if alert_store.acknowledge(alert_id):
            flash(f"Warning #{alert_id} is marked as seen.", "success")
        else:
            flash(alert_store.error or "This warning no longer exists.", "error")
        return redirect(_local(request.form.get("next")) or url_for("warning_detail", alert_id=alert_id))

    @app.route("/warnings/acknowledge-all", methods=["POST"])
    def acknowledge_all():
        if alert_store.acknowledge_all():
            flash("All open warnings are marked as seen.", "success")
        else:
            flash(alert_store.error or "The warnings could not be updated.", "error")
        return redirect(_local(request.form.get("next")) or url_for("warnings"))

    @app.route("/settings", methods=["GET", "POST"])
    def settings():
        # the detector reads these values every second, so a change applies at once
        db = Database(alert_store.db_path)
        try:
            form = None
            if request.method == "POST":
                try:
                    if "reset" in request.form:
                        db.reset_settings()
                        flash("The default settings are back.", "success")
                    else:
                        db.save_settings(request.form)
                        flash("Settings saved. Detection uses them from now on.", "success")
                    return redirect(url_for("settings"))
                except SettingsError as error:
                    flash(str(error), "error")
                    form = request.form
            current = db.get_settings()
        finally:
            db.close()
        if form is None:
            form = dict(current, bad_extensions=", ".join(current["bad_extensions"]))
        return render_template("settings.html", form=form)

    @app.route("/api/state")
    def api_state():
        return jsonify({
            "monitoring": get_monitoring_data(),
            "open_alerts": alert_store.all(status="open"),
            "error": alert_store.error,
        })

    return app
