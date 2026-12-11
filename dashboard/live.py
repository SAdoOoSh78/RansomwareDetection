import sqlite3

from flask import Blueprint, jsonify, render_template

from database import DEFAULT_DB_PATH, Database

live_bp = Blueprint("live", __name__, template_folder="templates",
                    static_folder="static", static_url_path="/live-static")

DB_PATH = DEFAULT_DB_PATH


def get_live_data(limit=20):
    db = Database(DB_PATH)
    try:
        events = [dict(row) for row in db.get_recent_events(limit)]
        warnings = [dict(row) for row in db.get_alerts(limit)]
    finally:
        db.close()
    return {
        "events": events,
        "warnings": warnings,
        "open_warnings": sum(1 for w in warnings if w["status"] == "open"),
    }


@live_bp.route("/api/live")
def api_live():
    try:
        return jsonify(get_live_data())
    except (sqlite3.Error, OSError):
        return jsonify({"error": "The data could not be read right now. Trying again..."}), 503


@live_bp.app_context_processor
def add_live_data():
    # lets any page use {% include "_live_panels.html" %}
    def live_data():
        try:
            return get_live_data()
        except (sqlite3.Error, OSError):
            return {"events": [], "warnings": [], "open_warnings": 0}
    return {"live_data": live_data}


@live_bp.route("/live")
def page():
    return render_template("live.html")
