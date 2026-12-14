import io
from datetime import date, timedelta

import pytest

import models
import reports
from tests.conftest import login, pid, stock
from utils import ValidationError, parse_date


# ------------------------------------------------------------ login & roles

def test_admin_can_log_in(client):
    res = login(client, "admin", "admin123")
    assert res.status_code == 302
    assert client.get("/dashboard").status_code == 200


def test_wrong_password_is_rejected(client):
    res = client.post("/login", data={"username": "admin", "password": "nope"})
    assert res.status_code == 200
    assert b"don&#39;t match" in res.data
    assert client.get("/dashboard").status_code == 302      # still logged out


def test_password_is_stored_hashed(db):
    stored = db.execute("SELECT password_hash FROM users WHERE username = 'admin'").fetchone()[0]
    assert stored != "admin123" and stored.startswith(("scrypt:", "pbkdf2:"))


def test_cashier_cannot_open_admin_pages(cashier):
    for url in ("/products", "/reports", "/dashboard", "/products/new"):
        assert cashier.get(url).status_code == 302          # bounced back to billing
    assert cashier.get("/billing").status_code == 200


def test_login_required_for_billing(client):
    assert client.get("/billing").status_code == 302
    assert client.post("/billing/checkout", json={"items": []}).status_code == 401


# ------------------------------------------------------------ billing logic

def test_sale_reduces_stock(db):
    models.create_sale(db, 1, [{"product_id": pid(db, "Rice 1kg"), "quantity": 3}])
    assert stock(db, "Rice 1kg") == 47


def test_total_and_discount_are_correct(db):
    sale_id = models.create_sale(db, 1, [{"product_id": pid(db, "Rice 1kg"), "quantity": 2},
                                         {"product_id": pid(db, "Soap"), "quantity": 1}], discount_pct=10)
    sale, items = models.get_sale(db, sale_id)
    assert sale["subtotal"] == 230.0
    assert sale["total_amount"] == 207.0
    assert len(items) == 2


def test_same_product_twice_becomes_one_line(db):
    p = pid(db, "Rice 1kg")
    sale_id = models.create_sale(db, 1, [{"product_id": p, "quantity": 1}, {"product_id": p, "quantity": 2}])
    _, items = models.get_sale(db, sale_id)
    assert len(items) == 1 and items[0]["quantity"] == 3


@pytest.mark.parametrize("qty", [0, -2, "abc", 1.5, ""])
def test_bad_quantities_are_rejected(db, qty):
    with pytest.raises(ValidationError):
        models.create_sale(db, 1, [{"product_id": pid(db, "Rice 1kg"), "quantity": qty}])
    assert stock(db, "Rice 1kg") == 50


def test_cannot_sell_more_than_stock_and_nothing_changes(db):
    items = [{"product_id": pid(db, "Soap"), "quantity": 5}, {"product_id": pid(db, "Milk 1L"), "quantity": 6}]
    with pytest.raises(ValidationError, match="Only 5 of Milk 1L"):
        models.create_sale(db, 1, items)
    assert stock(db, "Soap") == 100                              # rolled back, not half-sold
    assert db.execute("SELECT COUNT(*) FROM sales").fetchone()[0] == 0


def test_expired_product_cannot_be_sold(db):
    with pytest.raises(ValidationError, match="expired"):
        models.create_sale(db, 1, [{"product_id": pid(db, "Old Curd"), "quantity": 1}])


@pytest.mark.parametrize("discount", [-5, 80, "x"])
def test_invalid_discount_is_rejected(db, discount):
    with pytest.raises(ValidationError):
        models.create_sale(db, 1, [{"product_id": pid(db, "Soap"), "quantity": 1}], discount_pct=discount)


def test_empty_bill_is_rejected(db):
    with pytest.raises(ValidationError):
        models.create_sale(db, 1, [])


def test_checkout_endpoint_end_to_end(cashier, db):
    res = cashier.post("/billing/checkout", json={"items": [{"product_id": pid(db, "Soap"), "quantity": 2}], "discount": 0})
    assert res.status_code == 200
    bill = cashier.get(res.get_json()["url"])
    assert bill.status_code == 200 and b"Soap" in bill.data
    assert cashier.get(f"/bills/{res.get_json()['sale_id']}.pdf").data.startswith(b"%PDF")
    assert stock(db, "Soap") == 98


def test_checkout_endpoint_returns_friendly_error(cashier, db):
    res = cashier.post("/billing/checkout", json={"items": [{"product_id": pid(db, "Soap"), "quantity": 999}]})
    assert res.status_code == 400 and "Only 100" in res.get_json()["error"]


# ------------------------------------------------------------ products

def test_product_form_rejects_bad_values(db):
    good = {"name": "Tea", "category": "Beverages", "unit_price": "50", "stock_qty": "5"}
    assert models.clean_product_form(db, good)["unit_price"] == 50.0
    for bad in ({"unit_price": "-1"}, {"stock_qty": "-3"}, {"expiry_date": "31-02-2027"}, {"name": " "}, {"unit_price": "abc"}):
        with pytest.raises(ValidationError):
            models.clean_product_form(db, {**good, **bad})


def test_parse_date_accepts_only_real_dates():
    assert parse_date("2027-02-28") == "2027-02-28"
    with pytest.raises(ValidationError):
        parse_date("2027-02-30")


def test_admin_can_add_edit_search_and_delete(admin, db):
    admin.post("/products/new", data={"name": "Jam", "category": "Spreads", "unit_price": "99", "stock_qty": "12", "reorder_level": "4"})
    p = pid(db, "Jam")
    assert b"Jam" in admin.get("/products?q=jam").data
    admin.post(f"/products/{p}/edit", data={"name": "Jam", "category": "Spreads", "unit_price": "105", "stock_qty": "12", "reorder_level": "4"})
    assert db.execute("SELECT unit_price FROM products WHERE product_id = ?", (p,)).fetchone()[0] == 105
    admin.post(f"/products/{p}/delete")
    assert db.execute("SELECT COUNT(*) FROM products WHERE product_id = ?", (p,)).fetchone()[0] == 0


def test_product_with_sales_is_archived_not_deleted(db):
    p = pid(db, "Rice 1kg")
    models.create_sale(db, 1, [{"product_id": p, "quantity": 1}])
    assert models.delete_product(db, p) == "archived"
    assert models.get_product(db, p)["is_active"] == 0


def test_csv_import_saves_good_rows_and_reports_bad_ones(db):
    csv_text = ("name,category,unit_price,stock_qty,reorder_level,expiry_date\n"
                "Honey 500g,Spreads,250,20,5,2027-06-01\n"
                "Bad Row,Spreads,-10,5,5,\n"
                "Rice 1kg,Staples,110,60,10,\n")
    added, updated, problems = models.import_products_csv(db, csv_text.encode())
    assert (added, updated) == (1, 1) and len(problems) == 1 and "Row 3" in problems[0]
    assert db.execute("SELECT unit_price FROM products WHERE name = 'Rice 1kg'").fetchone()[0] == 110


def test_csv_import_without_required_columns_fails_cleanly(db):
    with pytest.raises(ValidationError, match="missing column"):
        models.import_products_csv(db, b"title,cost\nA,1\n")


# ------------------------------------------------------------ reports

def test_low_stock_and_expiry_reports(db):
    assert list(reports.low_stock(db)["name"]) == ["Milk 1L"]
    exp = reports.expiring(db, 15)
    assert list(exp["name"]) == ["Old Curd"] and exp.iloc[0]["days_left"] < 0


def test_kpis_match_the_bills(db):
    models.create_sale(db, 1, [{"product_id": pid(db, "Rice 1kg"), "quantity": 2}])            # 200
    models.create_sale(db, 1, [{"product_id": pid(db, "Soap"), "quantity": 4}], discount_pct=50)  # 60
    today = date.today().isoformat()
    k = reports.kpis(db, today, today)
    assert k["revenue"] == 260.0 and k["bills"] == 2 and k["avg_bill"] == 130.0 and k["units"] == 6
    assert k["top_category"] == "Staples"


def test_daily_report_fills_empty_days(db):
    models.create_sale(db, 1, [{"product_id": pid(db, "Soap"), "quantity": 1}])
    start = (date.today() - timedelta(days=3)).isoformat()
    daily = reports.daily_sales(db, start, date.today().isoformat())
    assert len(daily) == 4 and daily["revenue"].tolist() == [0, 0, 0, 30.0]


def test_slow_moving_lists_unsold_items(db):
    models.create_sale(db, 1, [{"product_id": pid(db, "Soap"), "quantity": 10}])
    names = reports.slow_moving(db, 30, 2)["name"].tolist()
    assert "Soap" not in names and "Rice 1kg" in names


def test_report_pages_and_exports_load(admin, db):
    models.create_sale(db, 1, [{"product_id": pid(db, "Soap"), "quantity": 1}])
    assert admin.get("/reports").status_code == 200
    data = admin.get("/reports/data?metric=units").get_json()
    assert {"daily", "top", "category", "monthly", "forecast"} <= set(data)
    assert admin.get("/reports/export/low-stock.csv").data.startswith(b"product_id")


def test_bad_date_range_never_crashes(admin):
    assert admin.get("/reports?start=banana&end=2020-01-01").status_code == 200
    assert admin.get("/reports?start=2026-05-01&end=2026-01-01").status_code == 200
    assert admin.get("/reports/data?start=oops").status_code == 400


def test_unknown_page_shows_friendly_404(admin):
    res = admin.get("/nothing-here")
    assert res.status_code == 404 and b"couldn" in res.data
