from urllib.parse import urlparse

from flask import Blueprint, flash, redirect, render_template, request, session, url_for

import models
from database import get_db

bp = Blueprint("auth", __name__)


def _safe_next(target):
    # only allow redirects to pages inside this app
    if target and target.startswith("/") and not urlparse(target).netloc and not target.startswith("//"):
        return target
    return None


@bp.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for("main.home"))
    if request.method == "POST":
        user = models.check_login(get_db(), request.form.get("username"), request.form.get("password"))
        if user is None:
            flash("That username and password don't match. Check them and try again.", "error")
        else:
            session.clear()
            session.update(user_id=user["user_id"], username=user["username"],
                           full_name=user["full_name"], role=user["role"])
            return redirect(_safe_next(request.args.get("next")) or url_for("main.home"))
    return render_template("login.html")


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("auth.login"))
