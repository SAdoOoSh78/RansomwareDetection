from flask import Blueprint, flash, redirect, render_template, request, url_for

from database import DEFAULT_DB_PATH, DEFAULTS, NUMBER_LIMITS, Database, SettingsError

settings_bp = Blueprint("settings", __name__, template_folder="templates")

DB_PATH = DEFAULT_DB_PATH


@settings_bp.route("/settings", methods=["GET", "POST"])
def page():
    db = Database(DB_PATH)
    try:
        if request.method == "POST":
            try:
                if request.form.get("action") == "reset":
                    db.reset_settings()
                    flash("Settings reset to the recommended values.", "success")
                else:
                    db.save_settings(request.form)
                    flash("Settings saved.", "success")
                return redirect(url_for("settings.page"))
            except SettingsError as error:
                flash(str(error), "error")
                # keep what the user typed so they can fix it
                return render_template("settings.html", values=request.form,
                                       defaults=DEFAULTS, limits=NUMBER_LIMITS), 400

        current = db.get_settings()
    finally:
        db.close()

    values = dict(current, bad_extensions=", ".join(current["bad_extensions"]))
    return render_template("settings.html", values=values,
                           defaults=DEFAULTS, limits=NUMBER_LIMITS)
