"""All the SQL for users, products and sales lives here (routes stay thin)."""
import csv
import io
from datetime import date, datetime, timedelta

from werkzeug.security import check_password_hash, generate_password_hash

from database import transaction
from utils import (ValidationError, money, parse_date, parse_float, parse_int)


# ------------------------------------------------------------ users

def create_user(db, username, full_name, password, role):
    if role not in ("admin", "cashier"):
        raise ValidationError("Role must be admin or cashier.")
    if len(password) < 6:
        raise ValidationError("Password needs at least 6 characters.")
    db.execute(
        "INSERT INTO users (username, full_name, password_hash, role) VALUES (?,?,?,?)",
        (username.strip(), full_name.strip(), generate_password_hash(password), role),
    )


def check_login(db, username, password):
    user = db.execute("SELECT * FROM users WHERE username = ?", ((username or "").strip(),)).fetchone()
    if user and check_password_hash(user["password_hash"], password or ""):
        return user
    return None


# ------------------------------------------------------------ products

def list_suppliers(db):
    return db.execute("SELECT * FROM suppliers ORDER BY name").fetchall()


def list_categories(db):
    rows = db.execute("SELECT DISTINCT category FROM products WHERE is_active = 1 ORDER BY category").fetchall()
    return [r["category"] for r in rows]


def get_product(db, product_id):
    return db.execute("SELECT * FROM products WHERE product_id = ?", (product_id,)).fetchone()


def list_products(db, q="", category="", flag="", near_days=15):
    today = date.today()
    sql = """SELECT p.*, s.name AS supplier_name
             FROM products p LEFT JOIN suppliers s ON s.supplier_id = p.supplier_id
             WHERE p.is_active = 1"""
    args = []
    q = (q or "").strip()
    if q:
        sql += " AND (p.name LIKE ? OR p.category LIKE ? OR CAST(p.product_id AS TEXT) = ?)"
        args += [f"%{q}%", f"%{q}%", q]
    if category:
        sql += " AND p.category = ?"
        args.append(category)
    if flag == "low":
        sql += " AND p.stock_qty <= p.reorder_level"
    elif flag == "out":
        sql += " AND p.stock_qty = 0"
    elif flag == "expiring":
        sql += " AND p.expiry_date IS NOT NULL AND p.expiry_date BETWEEN ? AND ?"
        args += [today.isoformat(), (today + timedelta(days=near_days)).isoformat()]
    elif flag == "expired":
        sql += " AND p.expiry_date IS NOT NULL AND p.expiry_date < ?"
        args.append(today.isoformat())
    sql += " ORDER BY p.name"
    return db.execute(sql, args).fetchall()


def clean_product_form(db, form):
    """Validate raw form/CSV values and return a clean dict. Raises ValidationError."""
    name = (form.get("name") or "").strip()
    category = (form.get("category") or "").strip()
    if not name:
        raise ValidationError("Product name is required.")
    if len(name) > 80:
        raise ValidationError("Product name is too long (80 characters max).")
    if not category:
        raise ValidationError("Category is required.")

    supplier_id = (form.get("supplier_id") or "").strip()
    if supplier_id:
        supplier_id = parse_int(supplier_id, "Supplier")
        if not db.execute("SELECT 1 FROM suppliers WHERE supplier_id = ?", (supplier_id,)).fetchone():
            raise ValidationError("That supplier does not exist.")
    else:
        supplier_id = None

    return {
        "name": name,
        "category": category,
        "unit_price": money(parse_float(form.get("unit_price"), "Price", minimum=0)),
        "stock_qty": parse_int(form.get("stock_qty"), "Stock quantity", minimum=0),
        "reorder_level": parse_int(form.get("reorder_level") or 10, "Reorder level", minimum=0),
        "expiry_date": parse_date(form.get("expiry_date"), "Expiry date", required=False),
        "supplier_id": supplier_id,
    }


def add_product(db, data):
    clash = db.execute("SELECT 1 FROM products WHERE name = ?", (data["name"],)).fetchone()
    if clash:
        raise ValidationError(f"A product called '{data['name']}' already exists.")
    cur = db.execute(
        """INSERT INTO products (name, category, unit_price, stock_qty, reorder_level, expiry_date, supplier_id)
           VALUES (:name, :category, :unit_price, :stock_qty, :reorder_level, :expiry_date, :supplier_id)""",
        data,
    )
    return cur.lastrowid


def update_product(db, product_id, data):
    clash = db.execute(
        "SELECT 1 FROM products WHERE name = ? AND product_id != ?", (data["name"], product_id)
    ).fetchone()
    if clash:
        raise ValidationError(f"Another product is already called '{data['name']}'.")
    db.execute(
        """UPDATE products SET name=:name, category=:category, unit_price=:unit_price,
           stock_qty=:stock_qty, reorder_level=:reorder_level, expiry_date=:expiry_date,
           supplier_id=:supplier_id WHERE product_id=:pid""",
        dict(data, pid=product_id),
    )


def delete_product(db, product_id):
    """Hard delete if the product was never sold, otherwise archive it so old bills stay intact.
    Returns 'deleted' or 'archived'."""
    used = db.execute("SELECT 1 FROM sale_items WHERE product_id = ? LIMIT 1", (product_id,)).fetchone()
    if used:
        db.execute("UPDATE products SET is_active = 0 WHERE product_id = ?", (product_id,))
        return "archived"
    db.execute("DELETE FROM products WHERE product_id = ?", (product_id,))
    return "deleted"


def search_for_billing(db, q="", category="", limit=40):
    sql = """SELECT product_id, name, category, unit_price, stock_qty, expiry_date
             FROM products WHERE is_active = 1"""
    args = []
    q = (q or "").strip()
    if q:
        sql += " AND (name LIKE ? OR CAST(product_id AS TEXT) = ?)"
        args += [f"%{q}%", q]
    if category:
        sql += " AND category = ?"
        args.append(category)
    sql += " ORDER BY (stock_qty = 0), name LIMIT ?"
    args.append(limit)
    return [dict(r) for r in db.execute(sql, args).fetchall()]


CSV_COLUMNS = ["name", "category", "unit_price", "stock_qty", "reorder_level", "expiry_date", "supplier"]


def import_products_csv(db, raw_bytes):
    """Returns (added, updated, problems). Good rows are saved even if some rows are bad."""
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValidationError("Could not read the file. Save it as a UTF-8 CSV and try again.")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValidationError("The CSV file is empty.")
    reader.fieldnames = [h.strip().lower() for h in reader.fieldnames]
    missing = [c for c in ("name", "category", "unit_price", "stock_qty") if c not in reader.fieldnames]
    if missing:
        raise ValidationError("CSV is missing column(s): " + ", ".join(missing) +
                              ". Expected: " + ", ".join(CSV_COLUMNS) + ".")

    added = updated = 0
    problems = []
    with transaction(db):
        for line_no, row in enumerate(reader, start=2):
            try:
                row = {k: (v or "").strip() for k, v in row.items() if k}
                supplier_name = row.get("supplier", "")
                if supplier_name:
                    s = db.execute("SELECT supplier_id FROM suppliers WHERE name = ?", (supplier_name,)).fetchone()
                    row["supplier_id"] = s["supplier_id"] if s else ""
                data = clean_product_form(db, row)
                existing = db.execute("SELECT product_id FROM products WHERE name = ?", (data["name"],)).fetchone()
                if existing:
                    update_product(db, existing["product_id"], data)
                    db.execute("UPDATE products SET is_active = 1 WHERE product_id = ?", (existing["product_id"],))
                    updated += 1
                else:
                    add_product(db, data)
                    added += 1
            except ValidationError as err:
                problems.append(f"Row {line_no}: {err}")
    return added, updated, problems


# ------------------------------------------------------------ billing

def create_sale(db, user_id, items, discount_pct=0, max_discount=50, when=None):
    """Turn a cart into a saved bill and deduct stock, all in one transaction.

    items: list of {"product_id": .., "quantity": ..}
    Returns the new sale_id. Raises ValidationError with a friendly message.
    """
    if not items:
        raise ValidationError("The bill is empty. Add at least one item.")

    wanted = {}
    for it in items:
        pid = parse_int(it.get("product_id"), "Product")
        qty = parse_int(it.get("quantity"), "Quantity")
        if qty <= 0:
            raise ValidationError("Quantity must be at least 1.")
        wanted[pid] = wanted.get(pid, 0) + qty            # same product twice -> one line

    discount = parse_float(discount_pct or 0, "Discount", minimum=0, maximum=max_discount)
    when = when or datetime.now()
    today = when.date().isoformat()

    with transaction(db):
        lines = []
        for pid, qty in wanted.items():
            p = db.execute("SELECT * FROM products WHERE product_id = ? AND is_active = 1", (pid,)).fetchone()
            if p is None:
                raise ValidationError(f"Product #{pid} is not available any more.")
            if p["expiry_date"] and p["expiry_date"] < today:
                raise ValidationError(f"{p['name']} expired on {p['expiry_date']} and cannot be sold.")
            if qty > p["stock_qty"]:
                raise ValidationError(f"Only {p['stock_qty']} of {p['name']} left in stock (you asked for {qty}).")
            lines.append((p, qty))

        subtotal = money(sum(p["unit_price"] * q for p, q in lines))
        total = money(subtotal * (1 - discount / 100))
        cur = db.execute(
            """INSERT INTO sales (sale_date, sale_time, user_id, subtotal, discount_pct, total_amount)
               VALUES (?,?,?,?,?,?)""",
            (today, when.strftime("%H:%M:%S"), user_id, subtotal, discount, total),
        )
        sale_id = cur.lastrowid
        for p, qty in lines:
            db.execute("INSERT INTO sale_items (sale_id, product_id, quantity, price) VALUES (?,?,?,?)",
                       (sale_id, p["product_id"], qty, p["unit_price"]))
            moved = db.execute(
                "UPDATE products SET stock_qty = stock_qty - ? WHERE product_id = ? AND stock_qty >= ?",
                (qty, p["product_id"], qty),
            )
            if moved.rowcount != 1:       # someone else sold it a moment ago
                raise ValidationError(f"Stock of {p['name']} changed while billing. Please try again.")
    return sale_id


def get_sale(db, sale_id):
    sale = db.execute(
        """SELECT s.*, u.full_name AS cashier FROM sales s JOIN users u ON u.user_id = s.user_id
           WHERE s.sale_id = ?""", (sale_id,)).fetchone()
    if not sale:
        return None, []
    items = db.execute(
        """SELECT si.*, p.name, (si.quantity * si.price) AS line_total
           FROM sale_items si JOIN products p ON p.product_id = si.product_id
           WHERE si.sale_id = ? ORDER BY si.sale_item_id""", (sale_id,)).fetchall()
    return sale, items


def list_sales(db, user_id=None, start=None, end=None, limit=200):
    sql = """SELECT s.*, u.full_name AS cashier,
                    (SELECT SUM(quantity) FROM sale_items WHERE sale_id = s.sale_id) AS units
             FROM sales s JOIN users u ON u.user_id = s.user_id WHERE 1=1"""
    args = []
    if user_id:
        sql += " AND s.user_id = ?"
        args.append(user_id)
    if start:
        sql += " AND s.sale_date >= ?"
        args.append(start)
    if end:
        sql += " AND s.sale_date <= ?"
        args.append(end)
    sql += " ORDER BY s.sale_date DESC, s.sale_time DESC LIMIT ?"
    args.append(limit)
    return db.execute(sql, args).fetchall()
