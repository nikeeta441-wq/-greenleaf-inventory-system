import math
import re
import secrets
from datetime import datetime
from functools import wraps

from flask import abort, current_app, flash, jsonify, redirect, request, session, url_for


class ValidationError(Exception):
    """Raised for bad user input. The message is safe to show on screen."""


# ---------- parsing / validation ----------

def parse_date(value, label="Date", required=True):
    value = (value or "").strip()
    if not value:
        if required:
            raise ValidationError(f"{label} is required.")
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date().isoformat()
    except ValueError:
        raise ValidationError(f"{label} must be a real date written as YYYY-MM-DD (got '{value}').")


def parse_int(value, label, minimum=None):
    try:
        n = int(str(value).strip())
    except (TypeError, ValueError):
        raise ValidationError(f"{label} must be a whole number.")
    if minimum is not None and n < minimum:
        raise ValidationError(f"{label} cannot be less than {minimum}.")
    return n


def parse_float(value, label, minimum=None, maximum=None):
    try:
        x = float(str(value).strip())
    except (TypeError, ValueError):
        raise ValidationError(f"{label} must be a number.")
    if math.isnan(x) or math.isinf(x):
        raise ValidationError(f"{label} must be a number.")
    if minimum is not None and x < minimum:
        raise ValidationError(f"{label} cannot be less than {minimum}.")
    if maximum is not None and x > maximum:
        raise ValidationError(f"{label} cannot be more than {maximum}.")
    return x


def money(x):
    return round(float(x) + 1e-9, 2)


# ---------- access control ----------

def _needs_login():
    if request.path.startswith("/api") or request.is_json:
        return jsonify(error="Your session ended. Please log in again."), 401
    flash("Please log in to continue.", "info")
    return redirect(url_for("auth.login", next=request.path))


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            return _needs_login()
        return view(*args, **kwargs)
    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            return _needs_login()
        if session.get("role") != "admin":
            if request.path.startswith("/api") or request.is_json:
                return jsonify(error="Only the admin can do that."), 403
            flash("That page is only for the admin account.", "error")
            return redirect(url_for("billing.billing"))
        return view(*args, **kwargs)
    return wrapped


# ---------- csrf (small home-made version) ----------

def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_hex(16)
    return session["_csrf"]


def check_csrf():
    if not current_app.config.get("CSRF_ENABLED", True):
        return
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        sent = request.headers.get("X-CSRF-Token") or request.form.get("_csrf") or ""
        if not secrets.compare_digest(sent, session.get("_csrf", "")):
            abort(400)


# ---------- template helpers ----------

def inr(value):
    """12345678.5 -> ₹1,23,45,678.50 (Indian digit grouping)."""
    try:
        value = float(value)
    except (TypeError, ValueError):
        value = 0.0
    sign = "-" if value < 0 else ""
    whole, frac = f"{abs(value):.2f}".split(".")
    if len(whole) > 3:
        head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", whole[:-3])
        whole = head + "," + whole[-3:]
    return f"{sign}₹{whole}.{frac}"


def nice_date(value):
    try:
        return datetime.strptime(value, "%Y-%m-%d").strftime("%d %b %Y")
    except (TypeError, ValueError):
        return value or ""


def init_app(app):
    app.jinja_env.filters["inr"] = inr
    app.jinja_env.filters["nice_date"] = nice_date
    app.jinja_env.globals["csrf_token"] = csrf_token
    app.before_request(check_csrf)
