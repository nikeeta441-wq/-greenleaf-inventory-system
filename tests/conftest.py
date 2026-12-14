import os
import sys
from datetime import date, timedelta

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database
import models
from app import create_app
from config import TestConfig


@pytest.fixture
def app(tmp_path):
    """A fresh app with its own throw-away database for every test."""
    class Cfg(TestConfig):
        DATABASE = str(tmp_path / "test.db")

    app = create_app(Cfg)
    db = database.connect(Cfg.DATABASE)
    models.create_user(db, "admin", "Test Admin", "admin123", "admin")
    models.create_user(db, "till1", "Test Cashier", "cashier123", "cashier")
    db.execute("INSERT INTO suppliers (name) VALUES ('Test Supplier')")
    far = (date.today() + timedelta(days=200)).isoformat()
    past = (date.today() - timedelta(days=2)).isoformat()
    rows = [
        ("Rice 1kg", "Staples", 100.0, 50, 10, far),
        ("Milk 1L", "Dairy", 60.0, 5, 8, far),            # already below reorder level
        ("Old Curd", "Dairy", 40.0, 10, 5, past),         # expired
        ("Soap", "Personal Care", 30.0, 100, 10, None),
    ]
    db.executemany("INSERT INTO products (name, category, unit_price, stock_qty, reorder_level, expiry_date) "
                   "VALUES (?,?,?,?,?,?)", rows)
    db.close()
    return app


@pytest.fixture
def db(app):
    conn = database.connect(app.config["DATABASE"])
    yield conn
    conn.close()


@pytest.fixture
def client(app):
    return app.test_client()


def login(client, username, password):
    return client.post("/login", data={"username": username, "password": password}, follow_redirects=False)


@pytest.fixture
def admin(client):
    login(client, "admin", "admin123")
    return client


@pytest.fixture
def cashier(client):
    login(client, "till1", "cashier123")
    return client


def pid(db, name):
    return db.execute("SELECT product_id FROM products WHERE name = ?", (name,)).fetchone()[0]


def stock(db, name):
    return db.execute("SELECT stock_qty FROM products WHERE name = ?", (name,)).fetchone()[0]
