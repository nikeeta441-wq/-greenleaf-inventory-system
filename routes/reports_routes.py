import io
from datetime import date, timedelta

from flask import Blueprint, Response, current_app, flash, jsonify, render_template, request

import reports
from database import get_db
from utils import ValidationError, admin_required, parse_date

bp = Blueprint("reports", __name__)


def _range_from_request():
    """Read ?start=&end=. Falls back to the last 30 days if missing or wrong."""
    end_default = date.today()
    start_default = end_default - timedelta(days=29)
    try:
        start = parse_date(request.args.get("start"), "Start date", required=False) or start_default.isoformat()
        end = parse_date(request.args.get("end"), "End date", required=False) or end_default.isoformat()
        if start > end:
            raise ValidationError("The start date must be on or before the end date.")
        if (date.fromisoformat(end) - date.fromisoformat(start)).days > 800:
            raise ValidationError("Please pick a range shorter than about two years.")
        return start, end, None
    except ValidationError as err:
        return start_default.isoformat(), end_default.isoformat(), str(err)


@bp.route("/reports")
@admin_required
def index():
    cfg = current_app.config
    db = get_db()
    start, end, problem = _range_from_request()
    if problem:
        flash(problem + " Showing the last 30 days instead.", "error")
    return render_template(
        "reports.html", start=start, end=end,
        k=reports.kpis(db, start, end, cfg["NEAR_EXPIRY_DAYS"]),
        low=reports.low_stock(db).to_dict("records"),
        expiring=reports.expiring(db, cfg["NEAR_EXPIRY_DAYS"]).to_dict("records"),
        slow=reports.slow_moving(db, cfg["SLOW_MOVING_DAYS"], cfg["SLOW_MOVING_MAX_UNITS"]).to_dict("records"),
        near_days=cfg["NEAR_EXPIRY_DAYS"], slow_days=cfg["SLOW_MOVING_DAYS"],
        daily_rows=reports.daily_sales(db, start, end).iloc[::-1].to_dict("records"),
        monthly_rows=reports.monthly_sales(db).iloc[::-1].to_dict("records"),
    )


@bp.route("/reports/data")
@admin_required
def data():
    db = get_db()
    start, end, problem = _range_from_request()
    if problem:
        return jsonify(error=problem), 400
    metric = "units" if request.args.get("metric") == "units" else "revenue"
    past, future = reports.forecast(db, metric)
    return jsonify(
        daily=reports.chart_daily(reports.daily_sales(db, start, end), metric),
        top=reports.chart_top(reports.top_products(db, start, end, metric), metric),
        category=reports.chart_category(reports.category_share(db, start, end), metric),
        monthly=reports.chart_monthly(reports.monthly_sales(db), metric),
        forecast=reports.chart_forecast(past, future, metric),
        forecast_total=round(float(future[metric].sum()), 2),
    )


@bp.route("/reports/export/<kind>.csv")
@admin_required
def export(kind):
    cfg = current_app.config
    db = get_db()
    start, end, _ = _range_from_request()
    tables = {
        "daily": lambda: reports.daily_sales(db, start, end),
        "monthly": lambda: reports.monthly_sales(db),
        "top-products": lambda: reports.top_products(db, start, end, "revenue", 10),
        "categories": lambda: reports.category_share(db, start, end),
        "low-stock": lambda: reports.low_stock(db),
        "expiry": lambda: reports.expiring(db, cfg["NEAR_EXPIRY_DAYS"]),
        "slow-moving": lambda: reports.slow_moving(db, cfg["SLOW_MOVING_DAYS"], cfg["SLOW_MOVING_MAX_UNITS"]),
    }
    if kind not in tables:
        flash("Unknown report.", "error")
        return Response("Unknown report", status=404)
    buf = io.StringIO()
    tables[kind]().to_csv(buf, index=False)
    return Response(buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename={kind}_{start}_to_{end}.csv"})
