from collections import defaultdict
from functools import wraps
from typing import NamedTuple

from flask import redirect, render_template, session

INCOME = "Income"


def usd(value):
    """Format value as USD with commas."""
    if value is None:
        value = 0
    return f"${value:,.2f}"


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


def missing_field(form, requirements, code=400):
    """Return an apology for the first blank field, or None if all are filled.

    requirements is a sequence of (field name, apology message) pairs.
    """
    for name, message in requirements:
        if not form.get(name):
            return apology(message, code)
    return None


def normalize_answer(answer):
    """Normalize a security answer so hashing is case and whitespace insensitive."""
    return answer.strip().lower()


def fetch_transactions(db, user_id, order="ASC"):
    """Return every transaction of a user, ordered by date."""
    direction = "DESC" if order.upper() == "DESC" else "ASC"
    return db.execute(
        f"SELECT * FROM transactions WHERE user_id = ? ORDER BY date {direction}",
        user_id
    )


class Summary(NamedTuple):
    """Totals and per-month breakdown of a user's transactions."""

    income: float
    expenses: float
    months: list
    income_data: list
    expense_data: list

    @property
    def balance(self):
        return self.income - self.expenses


def summarize(transactions):
    """Aggregate transactions into overall totals and monthly income/expense series."""
    income = 0.0
    expenses = 0.0
    monthly_income = defaultdict(float)
    monthly_expenses = defaultdict(float)

    for t in transactions:
        month = t["date"][:7]  # YYYY-MM
        amount = float(t["amount"])
        if t["type"] == INCOME:
            income += amount
            monthly_income[month] += amount
        else:
            expenses += amount
            monthly_expenses[month] += amount

    months = sorted(set(monthly_income) | set(monthly_expenses))
    return Summary(
        income=income,
        expenses=expenses,
        months=months,
        income_data=[monthly_income[m] for m in months],
        expense_data=[monthly_expenses[m] for m in months],
    )
