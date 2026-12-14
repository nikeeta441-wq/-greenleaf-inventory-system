# GreenLeaf Grocers: Inventory & Sales Management

A small web app for a neighbourhood grocery store. The owner manages products and stock and sees reports;
cashiers only make bills. Stock goes down automatically after every sale, and the app warns about low stock and
items close to expiry.

Built with **Flask, SQLite, pandas and Plotly**.

![Dashboard](docs/screenshots/dashboard.png)
![Billing](docs/screenshots/billing.png)
![Reports](docs/screenshots/reports.png)

## What it does

| Area | Features |
|---|---|
| Login | Admin and cashier roles, hashed passwords, cashiers can only bill and see their own bills |
| Products | Add, edit, delete, search, filter by category or status, CSV import and export |
| Billing | Multi-item bill, discount, automatic total, automatic stock deduction, print / PDF / CSV bill |
| Alerts | Low stock (at or below reorder level), expiring within 15 days, already expired |
| Reports | Daily and monthly sales, top 10 products, category share, slow movers, KPIs, date range, revenue/quantity switch, CSV export of every report |
| Extra | 7-day sales forecast, barcode-style entry (type or scan a product ID in the billing search and press Enter), Dockerfile |

## Run it on your computer

You need Python 3.10 or newer.

```bash
git clone https://github.com/nikeeta441-wq/greenleaf-inventory-system.git
cd greenleaf-inventory-system

python -m venv venv
venv\Scripts\activate          # Windows
source venv/bin/activate       # Mac / Linux

pip install -r requirements.txt
python seed_data.py            # creates the database with demo data
python app.py
```

Open <http://127.0.0.1:5000>. (Internet is needed once for the fonts and the Plotly chart library.)

| Role | Username | Password |
|---|---|---|
| Admin | `admin` | `admin123` |
| Cashier | `rohan` | `cashier123` |

`python seed_data.py --reset` wipes the database and loads fresh demo data.

### With Docker
```bash
docker build -t greenleaf .
docker run -p 8000:8000 greenleaf
```

## Tests

```bash
python -m pytest -v
```
34 tests, using a separate temporary database for each test. They cover login and roles, billing maths, stock
deduction, rollback on errors, validation, CSV import, reports and error pages. See `docs/test_report.txt`.

## Project layout

```
app.py              app factory + error pages
config.py           settings (expiry window, max discount ...)
database.py         connection, transactions
schema.sql          tables, constraints, indexes
models.py           SQL for users, products, billing
reports.py          pandas calculations and plotly charts
utils.py            validation, login decorators, CSRF, formatting
routes/             auth, main, products, billing, reports
templates/ static/  pages, CSS, JavaScript
seed_data.py        demo data (64 products, ~1000 bills)
tests/              pytest suite
docs/               ER diagram, test report, project report
```

## Design decisions

- **Billing is one transaction.** The bill, its items and the stock update are saved together. If any item fails
  (not enough stock, expired product), nothing is saved.
- **Prices are copied into `sale_items`.** Changing a price later does not change old bills.
- **Deleting a product that was already sold archives it** (`is_active = 0`) so old bills and reports stay correct.
- **Stock turnover** = units sold in the period / units currently on hand. There is no cost price in the data, so
  units are used instead of cost of goods sold.
- **Revenue in reports** uses the bill total after discount; discounts are spread across the bill's items so
  category and product figures add up to the revenue.
- **Forecast** = average of each weekday over the last 8 weeks, adjusted by the recent 2-week trend (capped at +/-15%).
- Money is stored as `REAL` rounded to 2 decimals. A bigger system should store paise as integers.

## Possible next steps
Email alerts for low stock, supplier purchase orders, multiple stores, a real barcode column.
