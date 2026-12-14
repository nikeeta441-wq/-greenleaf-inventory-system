from datetime import date, datetime, timedelta

from flask import Blueprint, current_app, redirect, render_template, session, url_for

import reports
from database import get_db
from utils import admin_required, login_required

bp = Blueprint("main", __name__)


@bp.route("/")
@login_required
def home():
    if session["role"] != "admin":
        return redirect(url_for("billing.billing"))
    return redirect(url_for("main.dashboard"))


@bp.route("/dashboard")
@admin_required
def dashboard():
    db = get_db()
    cfg = current_app.config
    end = date.today()
    start = end - timedelta(days=29)
    today_df = reports.daily_sales(db, end.isoformat(), end.isoformat()).iloc[0]
    return render_template(
        "dashboard.html",
        k=reports.kpis(db, start.isoformat(), end.isoformat(), cfg["NEAR_EXPIRY_DAYS"]),
        today=today_df,
        low=reports.low_stock(db).head(7).to_dict("records"),
        expiring=reports.expiring(db, cfg["NEAR_EXPIRY_DAYS"]).head(7).to_dict("records"),
        near_days=cfg["NEAR_EXPIRY_DAYS"],
        start=start.isoformat(), end=end.isoformat(), now_hour=datetime.now().hour,
    )
