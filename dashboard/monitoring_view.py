from database import Database
from flask import Flask, render_template, jsonify


def get_monitoring_data():
    db = Database("monitor_test.db")

    try:
        # Check monitoring heartbeat
        heartbeat = db.conn.execute(
            """
            SELECT setting_value
            FROM setting
            WHERE setting_key = 'monitoring_heartbeat'
                AND folder_id IS NULL
                AND julianday(setting_value)
                    > julianday('now', '-5 seconds')
                AND julianday(setting_value)
                    <= julianday('now')
            """
        ).fetchone()

        if heartbeat:
            monitoring_status = "Running"
        else:
            monitoring_status = "Stopped"

        # Count monitored folders
        folders = db.conn.execute(
            """
            SELECT
                COUNT(*) AS total,
                COUNT(CASE WHEN status = 'active'
                      THEN 1 END) AS active,
                COUNT(CASE WHEN status = 'paused'
                      THEN 1 END) AS paused
            FROM watched_folder
            WHERE status IN ('active', 'paused')
            """
        ).fetchone()

        # Count changes in the last 5 seconds
        changes = db.conn.execute(
            """
            SELECT COUNT(*) AS total
            FROM file_event
            WHERE julianday(occurred_at)
                BETWEEN julianday('now', '-5 seconds')
                AND julianday('now')
            """
        ).fetchone()

        # Get recent file activity
        recent = db.conn.execute(
            """
            SELECT
                file_event.file_name,
                file_event.event_type,
                file_event.occurred_at,
                watched_folder.path AS folder
            FROM file_event
            JOIN watched_folder
                ON file_event.folder_id = watched_folder.id
            ORDER BY file_event.occurred_at DESC,
                     file_event.id DESC
            LIMIT 20
            """
        ).fetchall()

        return {
            "monitoring_status": monitoring_status,
            "total_folders": folders["total"],
            "active_folders": folders["active"],
            "paused_folders": folders["paused"],
            "changes_last_5s": changes["total"],
            "recent": [dict(row) for row in recent]
        }

    finally:
        db.close()


# Temporary Flask app for testing Fady's dashboard
app = Flask(__name__)


@app.route("/")
def monitoring_page():
    return render_template(
        "monitoring.html",
        data=get_monitoring_data()
    )


@app.route("/api/monitoring")
def monitoring_api():
    return jsonify(get_monitoring_data())


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5001, debug=False)
