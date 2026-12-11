"""
The dashboard app: home page, folders and warnings in one Flask app.

    /                          monitoring status + the open warnings
    /folders                   folders & permissions (dashboard/folders.py)
    /warnings                  warning history
    /warnings/<id>             one warning: why, what to do, which files
    /api/state                 the same data as JSON
"""

import os

from flask import Flask, abort, jsonify, render_template

from dashboard.folders import folders_bp
from dashboard.monitoring_view import get_monitoring_data

NAV_ITEMS = [
    {"endpoint": "home", "label": "Dashboard"},
    {"endpoint": "folders.list_folders", "label": "Folders"},
    {"endpoint": "warnings", "label": "Warnings"},
]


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

    @app.route("/api/state")
    def api_state():
        return jsonify({
            "monitoring": get_monitoring_data(),
            "open_alerts": alert_store.all(status="open"),
            "error": alert_store.error,
        })

    return app
