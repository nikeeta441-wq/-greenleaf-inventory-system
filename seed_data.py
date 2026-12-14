"""Fills the database with demo data: 3 users, 6 suppliers, 64 products and ~1000 bills.

    python seed_data.py            # add demo data (only if the DB is empty)
    python seed_data.py --reset    # wipe everything and start again

Dates are relative to today, so the dashboard always looks alive.
"""
import argparse
import os
import random
from datetime import date, datetime, timedelta

from werkzeug.security import generate_password_hash

import database
from config import Config

random.seed(42)

USERS = [
    ("admin", "Meera Kapoor", "admin123", "admin"),
    ("rohan", "Rohan Sharma", "cashier123", "cashier"),
    ("simran", "Simran Kaur", "cashier123", "cashier"),
]

SUPPLIERS = [
    ("Punjab Agro Traders", "98765 43210", "orders@punjabagro.example"),
    ("Himalayan Dairy Co-op", "98140 22871", "sales@himdairy.example"),
    ("Sector 17 Wholesale", "99150 11234", "wholesale17@example.com"),
    ("Fresh Basket Farms", "98728 55012", "hello@freshbasket.example"),
    ("Shivalik Distributors", "97790 33445", "dist@shivalik.example"),
    ("CleanHome Supplies", "98760 90021", "care@cleanhome.example"),
]

# category: (supplier index, shelf life in days or None, [(name, price), ...])
CATALOG = {
    "Dairy & Eggs": (1, 6, [("Amul Taaza Milk 1L", 68), ("Amul Butter 500g", 285), ("Mother Dairy Curd 400g", 45),
                            ("Amul Paneer 200g", 95), ("Farm Eggs (tray of 12)", 84), ("Amul Cheese Slices 200g", 140),
                            ("Verka Lassi 200ml", 25), ("Nestle Milkmaid 400g", 150)]),
    "Fruits & Vegetables": (3, 7, [("Tomato 1kg", 40), ("Onion 1kg", 35), ("Potato 1kg", 30), ("Banana (dozen)", 60),
                                   ("Apple Shimla 1kg", 180), ("Spinach Bunch", 20), ("Green Chilli 250g", 25),
                                   ("Lemon (6 pcs)", 30)]),
    "Staples & Grains": (0, 300, [("Aashirvaad Atta 5kg", 265), ("India Gate Basmati 5kg", 640),
                                  ("Tata Salt 1kg", 28), ("Fortune Sunflower Oil 1L", 145),
                                  ("Tata Sampann Toor Dal 1kg", 165), ("Sugar 1kg", 46),
                                  ("Madhur Sugar 5kg", 225), ("Saffola Gold Oil 1L", 190)]),
    "Snacks": (2, 150, [("Maggi Masala Noodles 4-pack", 56), ("Parle-G Biscuits 800g", 90),
                        ("Lay's Classic Salted 52g", 20), ("Haldiram Bhujia 400g", 110),
                        ("Britannia Good Day 600g", 100), ("Kurkure Masala Munch 90g", 20),
                        ("Dark Fantasy Choco Fills", 40), ("Bingo Mad Angles 80g", 20)]),
    "Beverages": (4, 200, [("Tata Tea Gold 500g", 295), ("Nescafe Classic 100g", 330), ("Real Mango Juice 1L", 110),
                           ("Coca-Cola 750ml", 40), ("Bisleri Water 1L", 20), ("Bru Instant Coffee 100g", 285),
                           ("Frooti 600ml", 40), ("Red Label Tea 250g", 135)]),
    "Bakery": (2, 4, [("Britannia Brown Bread", 50), ("Harvest Gold White Bread", 45), ("Fruit Cake Slice", 35),
                      ("Pav Bhaji Buns (6 pcs)", 40), ("Butter Croissant", 55), ("Rusk Toast 300g", 70),
                      ("Atta Biscuits Jar", 120), ("Multigrain Bread", 65)]),
    "Personal Care": (4, None, [("Dettol Soap 125g (3 pack)", 135), ("Colgate Strong Teeth 200g", 110),
                                ("Clinic Plus Shampoo 340ml", 195), ("Dove Body Wash 250ml", 250),
                                ("Nivea Cream 100ml", 175), ("Gillette Guard Razor", 40),
                                ("Whisper Ultra 15 pads", 120), ("Patanjali Aloe Vera Gel", 130)]),
    "Household": (5, None, [("Surf Excel Matic 2kg", 480), ("Vim Dishwash Liquid 500ml", 105),
                            ("Harpic Toilet Cleaner 500ml", 98), ("Lizol Floor Cleaner 975ml", 210),
                            ("Good Knight Refill", 78), ("Scotch-Brite Scrub Pad", 30),
                            ("Colin Glass Cleaner 500ml", 95), ("Garbage Bags (30 pcs)", 99)]),
}

HOURS = [9, 9, 10, 10, 11, 12, 13, 14, 15, 16, 17, 17, 18, 18, 19, 19, 20]   # busy evenings


def build(db, days=120):
    today = date.today()

    for username, full_name, pw, role in USERS:
        db.execute("INSERT INTO users (username, full_name, password_hash, role) VALUES (?,?,?,?)",
                   (username, full_name, generate_password_hash(pw), role))
    for s in SUPPLIERS:
        db.execute("INSERT INTO suppliers (name, phone, email) VALUES (?,?,?)", s)

    products = []
    for category, (sup_idx, shelf, items) in CATALOG.items():
        for name, price in items:
            reorder = random.choice([10, 12, 15, 20, 25]) if shelf and shelf < 10 else random.choice([8, 10, 15, 20])
            stock = random.randint(reorder - 6, reorder - 1) if random.random() < 0.16 else random.randint(25, 140)
            stock = max(stock, 0)
            if shelf is None:
                expiry = None
            elif random.random() < 0.12:
                expiry = today + timedelta(days=random.randint(1, 14))
            else:
                expiry = today + timedelta(days=random.randint(max(shelf // 2, 20), shelf + 90))
            cur = db.execute(
                """INSERT INTO products (name, category, unit_price, stock_qty, reorder_level, expiry_date, supplier_id)
                   VALUES (?,?,?,?,?,?,?)""",
                (name, category, price, stock, reorder, expiry.isoformat() if expiry else None, sup_idx + 1))
            products.append({"id": cur.lastrowid, "price": price, "category": category})

    # two items that already expired, so the expiry report has something red in it
    for pid in random.sample([p["id"] for p in products if p["category"] in ("Dairy & Eggs", "Bakery")], 2):
        db.execute("UPDATE products SET expiry_date = ?, stock_qty = MAX(stock_qty, 6) WHERE product_id = ?",
                   ((today - timedelta(days=random.randint(1, 3))).isoformat(), pid))

    # popularity: a few fast sellers, a long tail, and some dead stock
    weights = {p["id"]: random.paretovariate(1.4) for p in products}
    dead = set(random.sample([p["id"] for p in products], 8))
    for pid in dead:
        weights[pid] = 0.02

    cashiers = [2, 3]
    now = datetime.now()
    total_bills = 0
    for back in range(days, -1, -1):
        day = today - timedelta(days=back)
        weekend = day.weekday() >= 5
        bills = random.randint(10, 17) if weekend else random.randint(5, 11)
        bills = int(bills * (0.85 + 0.3 * (days - back) / days))          # shop is slowly growing
        pool = [p for p in products if not (p["id"] in dead and back < 45)]
        pool_w = [weights[p["id"]] for p in pool]
        for _ in range(bills):
            hour = random.choice(HOURS)
            if back == 0 and hour >= now.hour:
                continue
            when = f"{hour:02d}:{random.randint(0, 59):02d}:{random.randint(0, 59):02d}"
            picked = {}
            for p in random.choices(pool, pool_w, k=random.choice([1, 2, 2, 3, 3, 4, 5, 6])):
                picked[p["id"]] = (p, picked.get(p["id"], (p, 0))[1] + random.choice([1, 1, 1, 2, 2, 3]))
            subtotal = round(sum(p["price"] * q for p, q in picked.values()), 2)
            discount = random.choice([0] * 8 + [5, 10])
            total = round(subtotal * (1 - discount / 100), 2)
            cur = db.execute(
                "INSERT INTO sales (sale_date, sale_time, user_id, subtotal, discount_pct, total_amount) VALUES (?,?,?,?,?,?)",
                (day.isoformat(), when, random.choice(cashiers), subtotal, discount, total))
            db.executemany("INSERT INTO sale_items (sale_id, product_id, quantity, price) VALUES (?,?,?,?)",
                           [(cur.lastrowid, p["id"], q, p["price"]) for p, q in picked.values()])
            total_bills += 1
    return len(products), total_bills


def main():
    parser = argparse.ArgumentParser(description="Load demo data into the GreenLeaf database")
    parser.add_argument("--reset", action="store_true", help="delete the existing database first")
    args = parser.parse_args()

    path = Config.DATABASE
    if args.reset and os.path.exists(path):
        os.remove(path)
    db = database.connect(path)
    database.create_tables(db)
    if db.execute("SELECT COUNT(*) FROM users").fetchone()[0]:
        print("Database already has data. Run with --reset to start fresh.")
        return
    with database.transaction(db):
        n_products, n_bills = build(db)
    print(f"Done: {len(USERS)} users, {len(SUPPLIERS)} suppliers, {n_products} products, {n_bills} bills.")
    print("Log in with  admin / admin123   or   rohan / cashier123")


if __name__ == "__main__":
    main()
