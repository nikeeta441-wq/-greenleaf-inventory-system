"""Numbers and charts. pandas does the maths, plotly draws the figures."""
import json
from datetime import date, timedelta

import pandas as pd
import plotly.graph_objects as go

LEAF, MANGO, CHILI, INK, MUTED, LINE = "#1E6B47", "#F0A92E", "#C93C2B", "#16241D", "#5F6F66", "#E3E8E1"
PALETTE = ["#1E6B47", "#F0A92E", "#7FB685", "#C93C2B", "#3F8F8A", "#B9C98A", "#8A5A44", "#D9A66B"]


# ---------------------------------------------------------------- data loading

def sales_lines(db, start="0000-01-01", end="9999-12-31"):
    """One row per item sold. 'amount' is the line value after the bill discount,
    so summing it matches the bill totals."""
    df = pd.read_sql_query(
        """SELECT s.sale_id, s.sale_date, s.subtotal, s.total_amount,
                  si.product_id, p.name, p.category, si.quantity, si.price
           FROM sale_items si
           JOIN sales s    ON s.sale_id = si.sale_id
           JOIN products p ON p.product_id = si.product_id
           WHERE s.sale_date BETWEEN ? AND ?""",
        db, params=[start, end])
    if df.empty:
        df["amount"] = pd.Series(dtype=float)
        return df
    ratio = df["total_amount"] / df["subtotal"].where(df["subtotal"] > 0, 1)
    df["amount"] = (df["quantity"] * df["price"] * ratio).round(2)
    return df


# ---------------------------------------------------------------- tables

def daily_sales(db, start, end):
    days = pd.date_range(start, end, freq="D").strftime("%Y-%m-%d")
    lines = sales_lines(db, start, end)
    out = pd.DataFrame({"date": days, "bills": 0, "units": 0, "revenue": 0.0}).set_index("date")
    if not lines.empty:
        bills = lines.drop_duplicates("sale_id").groupby("sale_date").agg(
            bills=("sale_id", "count"), revenue=("total_amount", "sum"))
        units = lines.groupby("sale_date")["quantity"].sum()
        out.loc[bills.index, ["bills", "revenue"]] = bills[["bills", "revenue"]].values
        out.loc[units.index, "units"] = units.values
    out["revenue"] = out["revenue"].round(2)
    out[["bills", "units"]] = out[["bills", "units"]].astype(int)
    return out.reset_index()


def monthly_sales(db):
    lines = sales_lines(db)
    if lines.empty:
        return pd.DataFrame(columns=["month", "bills", "units", "revenue"])
    lines["month"] = lines["sale_date"].str[:7]
    bills = lines.drop_duplicates("sale_id").groupby("month").agg(
        bills=("sale_id", "count"), revenue=("total_amount", "sum"))
    units = lines.groupby("month")["quantity"].sum().rename("units")
    out = bills.join(units).reset_index()
    out["revenue"] = out["revenue"].round(2)
    return out[["month", "bills", "units", "revenue"]]


def top_products(db, start, end, metric="revenue", n=10):
    lines = sales_lines(db, start, end)
    if lines.empty:
        return pd.DataFrame(columns=["name", "category", "units", "revenue"])
    g = lines.groupby(["name", "category"], as_index=False).agg(units=("quantity", "sum"), revenue=("amount", "sum"))
    g["revenue"] = g["revenue"].round(2)
    return g.sort_values("units" if metric == "units" else "revenue", ascending=False).head(n).reset_index(drop=True)


def category_share(db, start, end):
    lines = sales_lines(db, start, end)
    if lines.empty:
        return pd.DataFrame(columns=["category", "units", "revenue", "revenue_share", "units_share"])
    g = lines.groupby("category", as_index=False).agg(units=("quantity", "sum"), revenue=("amount", "sum"))
    g["revenue_share"] = (g["revenue"] / g["revenue"].sum() * 100).round(1)
    g["units_share"] = (g["units"] / g["units"].sum() * 100).round(1)
    g["revenue"] = g["revenue"].round(2)
    return g.sort_values("revenue", ascending=False).reset_index(drop=True)


def low_stock(db):
    return pd.read_sql_query(
        """SELECT p.product_id, p.name, p.category, p.stock_qty, p.reorder_level,
                  (p.reorder_level * 2 - p.stock_qty) AS suggested_order, s.name AS supplier, s.phone
           FROM products p LEFT JOIN suppliers s ON s.supplier_id = p.supplier_id
           WHERE p.is_active = 1 AND p.stock_qty <= p.reorder_level
           ORDER BY (p.stock_qty * 1.0 / MAX(p.reorder_level, 1)), p.name""", db)


def expiring(db, days=15):
    today = date.today()
    df = pd.read_sql_query(
        """SELECT product_id, name, category, stock_qty, expiry_date
           FROM products
           WHERE is_active = 1 AND stock_qty > 0 AND expiry_date IS NOT NULL AND expiry_date <= ?
           ORDER BY expiry_date""", db, params=[(today + timedelta(days=days)).isoformat()])
    df["days_left"] = (pd.to_datetime(df["expiry_date"]) - pd.Timestamp(today)).dt.days
    return df


def slow_moving(db, days=30, max_units=2):
    since = (date.today() - timedelta(days=days)).isoformat()
    df = pd.read_sql_query(
        """SELECT p.product_id, p.name, p.category, p.stock_qty, p.unit_price,
                  COALESCE(SUM(CASE WHEN s.sale_date >= ? THEN si.quantity END), 0) AS units_sold,
                  MAX(s.sale_date) AS last_sold
           FROM products p
           LEFT JOIN sale_items si ON si.product_id = p.product_id
           LEFT JOIN sales s ON s.sale_id = si.sale_id
           WHERE p.is_active = 1 AND p.stock_qty > 0
           GROUP BY p.product_id""", db, params=[since])
    df = df[df["units_sold"] <= max_units].copy()
    df["stock_value"] = (df["stock_qty"] * df["unit_price"]).round(2)
    return df.sort_values(["units_sold", "stock_value"], ascending=[True, False]).reset_index(drop=True)


# ---------------------------------------------------------------- KPIs

def kpis(db, start, end, near_days=15):
    lines = sales_lines(db, start, end)
    if lines.empty:
        revenue, bills, units = 0.0, 0, 0
    else:
        revenue = float(lines.drop_duplicates("sale_id")["total_amount"].sum())
        bills, units = int(lines["sale_id"].nunique()), int(lines["quantity"].sum())
    on_hand = db.execute("SELECT COALESCE(SUM(stock_qty), 0) FROM products WHERE is_active = 1").fetchone()[0]
    cats = category_share(db, start, end)
    return {
        "revenue": round(revenue, 2),
        "bills": bills,
        "units": units,
        "avg_bill": round(revenue / bills, 2) if bills else 0.0,
        # units sold in the period / units currently on the shelves (no cost price stored, so we use units)
        "turnover": round(units / on_hand, 2) if on_hand else 0.0,
        "low_stock": len(low_stock(db)),
        "expiring": int((expiring(db, near_days)["days_left"] >= 0).sum()),
        "top_category": cats.iloc[0]["category"] if not cats.empty else "-",
        "top_category_share": float(cats.iloc[0]["revenue_share"]) if not cats.empty else 0.0,
    }


def forecast(db, metric="revenue", days=7, history=56):
    """Average of each weekday over the last 8 weeks, nudged by the recent trend."""
    col = "units" if metric == "units" else "revenue"
    end = date.today()
    d = daily_sales(db, (end - timedelta(days=history - 1)).isoformat(), end.isoformat())
    d["date"] = pd.to_datetime(d["date"])
    by_weekday = d.groupby(d["date"].dt.dayofweek)[col].mean()
    recent, before = d[col].tail(14).mean(), d[col].iloc[-28:-14].mean()
    trend = min(max(recent / before, 0.85), 1.15) if before > 0 else 1.0
    rows = []
    for i in range(1, days + 1):
        day = end + timedelta(days=i)
        rows.append({"date": pd.Timestamp(day), col: round(float(by_weekday.get(day.weekday(), 0)) * trend, 2)})
    return d.tail(21)[["date", col]], pd.DataFrame(rows)


# ---------------------------------------------------------------- charts

def _base(fig, height=320, **extra):
    layout = dict(
        height=height, margin=dict(l=48, r=12, t=18, b=40), paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)", font=dict(family="Figtree, sans-serif", color=INK, size=13),
        hoverlabel=dict(font_family="Figtree, sans-serif"), legend=dict(orientation="h", y=1.12, x=0),
        xaxis=dict(gridcolor=LINE, linecolor=LINE), yaxis=dict(gridcolor=LINE, zeroline=False))
    layout.update(extra)
    fig.update_layout(**layout)
    return json.loads(fig.to_json())


def _label(metric):
    return "Units sold" if metric == "units" else "Revenue (₹)"


def chart_daily(df, metric):
    col = "units" if metric == "units" else "revenue"
    fig = go.Figure()
    fig.add_bar(x=df["date"], y=df[col], name=_label(metric), marker_color=LEAF, opacity=0.85,
                hovertemplate="%{x}<br>%{y:,.0f}<extra></extra>")
    fig.add_scatter(x=df["date"], y=df[col].rolling(7, min_periods=1).mean().round(2), name="7-day average",
                    line=dict(color=MANGO, width=3), hovertemplate="%{y:,.0f}<extra>7-day avg</extra>")
    return _base(fig, yaxis_title=_label(metric))


def chart_top(df, metric):
    col = "units" if metric == "units" else "revenue"
    d = df.sort_values(col)
    fig = go.Figure(go.Bar(x=d[col], y=d["name"], orientation="h", marker_color=LEAF,
                           hovertemplate="%{y}<br>%{x:,.0f}<extra></extra>"))
    return _base(fig, height=380, margin=dict(l=190, r=12, t=18, b=40), xaxis_title=_label(metric))


def chart_category(df, metric):
    col = "units" if metric == "units" else "revenue"
    fig = go.Figure(go.Pie(labels=df["category"], values=df[col], hole=0.55, sort=False,
                           marker=dict(colors=PALETTE, line=dict(color="#fff", width=2)),
                           textinfo="percent", hovertemplate="%{label}<br>%{value:,.0f} (%{percent})<extra></extra>"))
    return _base(fig, height=380, legend=dict(orientation="v", x=1.0, y=0.5), margin=dict(l=10, r=10, t=10, b=10))


def chart_monthly(df, metric):
    col = "units" if metric == "units" else "revenue"
    fig = go.Figure(go.Scatter(x=df["month"], y=df[col], mode="lines+markers", line=dict(color=LEAF, width=3),
                               marker=dict(size=9, color=MANGO, line=dict(color=LEAF, width=2)),
                               hovertemplate="%{x}<br>%{y:,.0f}<extra></extra>"))
    return _base(fig, yaxis_title=_label(metric), xaxis=dict(type="category", gridcolor=LINE))


def chart_forecast(past, future, metric):
    col = "units" if metric == "units" else "revenue"
    fig = go.Figure()
    fig.add_scatter(x=past["date"], y=past[col], name="Actual", line=dict(color=LEAF, width=3))
    bridge_x = [past["date"].iloc[-1]] + list(future["date"])
    bridge_y = [past[col].iloc[-1]] + list(future[col])
    fig.add_scatter(x=bridge_x, y=bridge_y, name="Forecast", line=dict(color=MANGO, width=3, dash="dot"),
                    mode="lines+markers")
    return _base(fig, yaxis_title=_label(metric))
