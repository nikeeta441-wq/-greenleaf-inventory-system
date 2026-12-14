import csv
import io

from flask import (Blueprint, Response, abort, current_app, flash, jsonify, redirect, render_template,
                   request, session, url_for)
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

import models
from database import get_db
from utils import ValidationError, login_required, parse_date

bp = Blueprint("billing", __name__)


@bp.route("/billing")
@login_required
def billing():
    return render_template("billing.html", categories=models.list_categories(get_db()),
                           max_discount=current_app.config["MAX_DISCOUNT"])


@bp.route("/billing/checkout", methods=["POST"])
@login_required
def checkout():
    payload = request.get_json(silent=True) or {}
    try:
        sale_id = models.create_sale(get_db(), session["user_id"], payload.get("items", []),
                                     payload.get("discount", 0), current_app.config["MAX_DISCOUNT"])
    except ValidationError as err:
        return jsonify(error=str(err)), 400
    return jsonify(sale_id=sale_id, url=url_for("billing.receipt", sale_id=sale_id))


def _load_bill_or_404(sale_id):
    sale, items = models.get_sale(get_db(), sale_id)
    if sale is None:
        abort(404)
    if session["role"] != "admin" and sale["user_id"] != session["user_id"]:
        abort(404)          # cashiers only see their own bills
    return sale, items


@bp.route("/bills")
@login_required
def bills():
    start, end = request.args.get("start", ""), request.args.get("end", "")
    try:
        start = parse_date(start, "Start date", required=False)
        end = parse_date(end, "End date", required=False)
    except ValidationError as err:
        flash(str(err), "error")
        start = end = None
    own = None if session["role"] == "admin" else session["user_id"]
    return render_template("bills.html", sales=models.list_sales(get_db(), own, start, end),
                           start=start or "", end=end or "")


@bp.route("/bills/<int:sale_id>")
@login_required
def receipt(sale_id):
    sale, items = _load_bill_or_404(sale_id)
    return render_template("receipt.html", sale=sale, items=items)


@bp.route("/bills/<int:sale_id>.csv")
@login_required
def receipt_csv(sale_id):
    sale, items = _load_bill_or_404(sale_id)
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["bill_no", "date", "time", "cashier", "item", "quantity", "price", "line_total"])
    for it in items:
        w.writerow([sale["sale_id"], sale["sale_date"], sale["sale_time"], sale["cashier"],
                    it["name"], it["quantity"], f"{it['price']:.2f}", f"{it['line_total']:.2f}"])
    w.writerow([])
    w.writerow(["", "", "", "", "Subtotal", "", "", f"{sale['subtotal']:.2f}"])
    w.writerow(["", "", "", "", f"Discount {sale['discount_pct']:g}%", "", "",
                f"-{sale['subtotal'] - sale['total_amount']:.2f}"])
    w.writerow(["", "", "", "", "Total", "", "", f"{sale['total_amount']:.2f}"])
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename=bill_{sale_id}.csv"})


@bp.route("/bills/<int:sale_id>.pdf")
@login_required
def receipt_pdf(sale_id):
    sale, items = _load_bill_or_404(sale_id)
    width, height = 80 * mm, (70 + 9 * len(items) + 30) * mm
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(width, height))
    y = height - 10 * mm
    c.setFont("Helvetica-Bold", 14)
    c.drawCentredString(width / 2, y, "GreenLeaf Grocers")
    y -= 5 * mm
    c.setFont("Helvetica", 8)
    c.drawCentredString(width / 2, y, "Fresh, local, every day")
    y -= 8 * mm
    c.drawString(6 * mm, y, f"Bill #{sale['sale_id']:05d}")
    c.drawRightString(width - 6 * mm, y, f"{sale['sale_date']} {sale['sale_time'][:5]}")
    y -= 4 * mm
    c.drawString(6 * mm, y, f"Cashier: {sale['cashier']}")
    y -= 4 * mm
    c.line(6 * mm, y, width - 6 * mm, y)
    y -= 5 * mm
    # note: the built-in PDF font has no rupee sign, so we write Rs.
    for it in items:
        c.drawString(6 * mm, y, it["name"][:32])
        y -= 4 * mm
        c.drawString(9 * mm, y, f"{it['quantity']} x {it['price']:.2f}")
        c.drawRightString(width - 6 * mm, y, f"{it['line_total']:.2f}")
        y -= 5 * mm
    c.line(6 * mm, y, width - 6 * mm, y)
    y -= 5 * mm
    c.drawString(6 * mm, y, "Subtotal")
    c.drawRightString(width - 6 * mm, y, f"Rs. {sale['subtotal']:.2f}")
    y -= 4.5 * mm
    c.drawString(6 * mm, y, f"Discount ({sale['discount_pct']:g}%)")
    c.drawRightString(width - 6 * mm, y, f"- Rs. {sale['subtotal'] - sale['total_amount']:.2f}")
    y -= 6 * mm
    c.setFont("Helvetica-Bold", 11)
    c.drawString(6 * mm, y, "Total")
    c.drawRightString(width - 6 * mm, y, f"Rs. {sale['total_amount']:.2f}")
    y -= 8 * mm
    c.setFont("Helvetica", 8)
    c.drawCentredString(width / 2, y, "Thank you, see you again!")
    c.save()
    return Response(buf.getvalue(), mimetype="application/pdf",
                    headers={"Content-Disposition": f"inline; filename=bill_{sale_id}.pdf"})
