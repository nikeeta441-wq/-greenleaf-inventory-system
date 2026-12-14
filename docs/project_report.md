# Project report: GreenLeaf Grocers

## 1. Problem
Paper registers and scattered spreadsheets cause stock-outs, expiry losses and billing mistakes. The owner has no quick view of sales.

## 2. Design
- Tables: users, suppliers, products, sales, sale_items (see `er_diagram.md`).
- Flask app split into models, routes, database, reports and utils.
- Billing in one database transaction.

## 3. Challenges
- Keeping stock correct while billing. If one item in a bill is out of stock, nothing should be saved. I used one database transaction for the whole bill.
- Deleting products that were already sold. Erasing them would break old bills, so the app archives them instead.
- Stock turnover without cost price. I defined it as units sold divided by units currently in stock.
- Setting up Python and GitHub for the first time took some time to understand.

## 4. What I learned
- How to design a database with primary keys, foreign keys and constraints.
- How a Flask app is organised into routes, models, reports and utils.
- How to use pandas for daily revenue, top products and category share.
- How to write tests with pytest using a separate test database.
- How to upload and share a project on GitHub.

## 5. Results
For the last 30 days of the demo data:
- Total revenue: ₹1,67,112.65
- Average bill value: ₹584.31 (across 286 bills)
- Stock turnover: 0.36x
- Items to reorder (low stock): 15
- Best category: Staples & Grains with 32.6% of revenue

All 34 automated tests pass (see docs/test_report.txt).
