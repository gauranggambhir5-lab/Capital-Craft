from flask import redirect, render_template, session
from functools import wraps
from datetime import datetime


def apology(message, code=400):
    def escape(s):
        for old, new in [("-", "--"), (" ", "-"), ("_", "__"), ("?", "~q"),
                         ("%", "~p"), ("#", "~h"), ("/", "~s"), ("\"", "''")]:
            s = s.replace(old, new)
        return s
    return render_template("apology.html", top=code, bottom=escape(message)), code


def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if session.get("user_id") is None:
            return redirect("/login")
        return f(*args, **kwargs)
    return decorated_function


def parse_amount(value):
    """Return value as a positive float, or raise ValueError with a user-facing message."""
    try:
        amount = float(value)
    except (TypeError, ValueError):
        raise ValueError("Amount must be a number")
    if amount != amount or amount in (float("inf"), float("-inf")):
        raise ValueError("Amount must be a finite number")
    if amount <= 0:
        raise ValueError("Amount must be positive")
    return amount


def parse_date(value):
    """Return value as a YYYY-MM-DD string, or raise ValueError with a user-facing message."""
    try:
        return datetime.strptime(value, "%Y-%m-%d").strftime("%Y-%m-%d")
    except (TypeError, ValueError):
        raise ValueError("Date must be in YYYY-MM-DD format")
