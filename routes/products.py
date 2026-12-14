import csv
import io
from datetime import date

from flask import (Blueprint, Response, current_app, flash, jsonify, redirect, render_template, request,
                   url_for)

import models
from database import get_db
from utils import ValidationError, admin_required, login_required

bp = Blueprint("products", __name__)


@bp.route("/products")
@admin_required
def index():
    db = get_db()
    q, category, flag = request.args.get("q", ""), request.args.get("category", ""), request.args.get("flag", "")
    rows = models.list_products(db, q, category, flag, current_app.config["NEAR_EXPIRY_DAYS"])
    return render_template("products.html", products=rows, categories=models.list_categories(db),
                           q=q, category=category, flag=flag, today_iso=date.today().isoformat())


def _form_page(product=None, values=None):
    db = get_db()
    return render_template("product_form.html", product=product, values=values or {},
                           suppliers=models.list_suppliers(db), categories=models.list_categories(db))


@bp.route("/products/new", methods=["GET", "POST"])
@admin_required
def create():
    if request.method == "POST":
        db = get_db()
        try:
            data = models.clean_product_form(db, request.form)
            models.add_product(db, data)
            flash(f"{data['name']} was added.", "success")
            return redirect(url_for("products.index"))
        except ValidationError as err:
            flash(str(err), "error")
        return _form_page(values=request.form)
    return _form_page()


@bp.route("/products/<int:product_id>/edit", methods=["GET", "POST"])
@admin_required
def edit(product_id):
    db = get_db()
    product = models.get_product(db, product_id)
    if product is None or not product["is_active"]:
        flash("That product could not be found.", "error")
        return redirect(url_for("products.index"))
    if request.method == "POST":
        try:
            data = models.clean_product_form(db, request.form)
            models.update_product(db, product_id, data)
            flash(f"{data['name']} was updated.", "success")
            return redirect(url_for("products.index"))
        except ValidationError as err:
            flash(str(err), "error")
        return _form_page(product, request.form)
    return _form_page(product, dict(product))


@bp.route("/products/<int:product_id>/delete", methods=["POST"])
@admin_required
def delete(product_id):
    db = get_db()
    product = models.get_product(db, product_id)
    if product is None:
        flash("That product could not be found.", "error")
    elif models.delete_product(db, product_id) == "archived":
        flash(f"{product['name']} has past sales, so it was archived instead of erased. "
              "Old bills still show it correctly.", "info")
    else:
        flash(f"{product['name']} was deleted.", "success")
    return redirect(url_for("products.index"))


@bp.route("/products/import", methods=["GET", "POST"])
@admin_required
def import_csv():
    result = None
    if request.method == "POST":
        file = request.files.get("file")
        if not file or not file.filename:
            flash("Choose a CSV file first.", "error")
        elif not file.filename.lower().endswith(".csv"):
            flash("Only .csv files can be imported.", "error")
        else:
            try:
                added, updated, problems = models.import_products_csv(get_db(), file.read())
                result = {"added": added, "updated": updated, "problems": problems}
                flash(f"Import finished: {added} added, {updated} updated, {len(problems)} skipped.",
                      "success" if not problems else "info")
            except ValidationError as err:
                flash(str(err), "error")
    return render_template("import.html", result=result, columns=models.CSV_COLUMNS)


@bp.route("/products/import/template.csv")
@admin_required
def import_template():
    sample = "name,category,unit_price,stock_qty,reorder_level,expiry_date,supplier\n" \
             "Sample Basmati Rice 1kg,Staples & Grains,145,40,15,2027-03-31,\n"
    return Response(sample, mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=product_import_template.csv"})


@bp.route("/products/export.csv")
@admin_required
def export_csv():
    rows = models.list_products(get_db(), near_days=current_app.config["NEAR_EXPIRY_DAYS"])
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["product_id"] + models.CSV_COLUMNS)
    for r in rows:
        w.writerow([r["product_id"], r["name"], r["category"], r["unit_price"], r["stock_qty"],
                    r["reorder_level"], r["expiry_date"] or "", r["supplier_name"] or ""])
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=products.csv"})


@bp.route("/api/products/search")
@login_required
def api_search():
    items = models.search_for_billing(get_db(), request.args.get("q", ""), request.args.get("category", ""))
    return jsonify(items)
