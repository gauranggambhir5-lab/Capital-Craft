import os
import secrets
from collections import defaultdict
from datetime import timedelta

from cs50 import SQL
from flask import Flask, redirect, render_template, request, session
from flask_session import Session
from flask_wtf.csrf import CSRFError, CSRFProtect
from werkzeug.security import check_password_hash, generate_password_hash

from helpers import (
    RateLimiter,
    apology,
    login_required,
    validate_password,
    validate_security_answer,
    validate_transaction,
    validate_username,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE_PATH = os.environ.get("DATABASE_PATH", os.path.join(BASE_DIR, "capital.db"))

app = Flask(__name__)

# Custom Jinja filter to format values as USD with commas and 2 decimals


def usd(value):
    """Format value as USD with commas."""
    if value is None:
        value = 0
    return f"${value:,.2f}"


app.jinja_env.filters["usd"] = usd

# A stable SECRET_KEY keeps session cookies signed across restarts; a random
# fallback keeps development runs working without leaving a key in the repo.
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)

app.config["SESSION_PERMANENT"] = False
app.config["SESSION_TYPE"] = "filesystem"
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.environ.get("SESSION_COOKIE_SECURE", "").lower() in ("1", "true", "yes")
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=12)
app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024
Session(app)
csrf = CSRFProtect(app)

login_limiter = RateLimiter()
reset_limiter = RateLimiter()

if not os.path.exists(DATABASE_PATH):
    open(DATABASE_PATH, "a").close()

db = SQL(f"sqlite:///{DATABASE_PATH}")

# Create tables
db.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL UNIQUE,
        hash TEXT NOT NULL,
        security_answer TEXT NOT NULL
    )
""")

db.execute("""
    CREATE TABLE IF NOT EXISTS transactions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        type TEXT NOT NULL,
        category TEXT NOT NULL,
        amount NUMERIC NOT NULL,
        description TEXT,
        date TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id)
    )
""")

# Automatically update existing database schema if security_answer is missing
try:
    db.execute("ALTER TABLE users ADD COLUMN security_answer TEXT NOT NULL DEFAULT 'default'")
except Exception:
    pass


CONTENT_SECURITY_POLICY = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "font-src 'self' https://cdn.jsdelivr.net; "
    "img-src 'self' data:; "
    "form-action 'self'; "
    "frame-ancestors 'none'; "
    "base-uri 'self'"
)


@app.after_request
def after_request(response):
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Expires"] = "0"
    response.headers["Pragma"] = "no-cache"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
    return response


@app.errorhandler(CSRFError)
def handle_csrf_error(error):
    return apology("request could not be verified, please try again", 400)


@app.route("/")
@login_required
def index():
    transactions = db.execute(
        "SELECT * FROM transactions WHERE user_id = ? ORDER BY date ASC",
        session["user_id"]
    )

    income = 0
    expenses = 0

    monthly_income = defaultdict(float)
    monthly_expenses = defaultdict(float)

    for t in transactions:
        month = t["date"][:7]  # Get YYYY-MM
        amt = float(t["amount"])
        if t["type"] == "Income":
            income += amt
            monthly_income[month] += amt
        else:
            expenses += amt
            monthly_expenses[month] += amt

    # Prepare labels and dataset arrays for Chart.js
    all_months = sorted(list(set(list(monthly_income.keys()) + list(monthly_expenses.keys()))))
    income_data = [monthly_income[m] for m in all_months]
    expense_data = [monthly_expenses[m] for m in all_months]

    # Get recent 5 transactions for summary list
    recent = sorted(transactions, key=lambda x: x["date"], reverse=True)[:5]

    return render_template("index.html",
                           income=income,
                           expenses=expenses,
                           balance=income - expenses,
                           recent=recent,
                           months=all_months,
                           income_data=income_data,
                           expense_data=expense_data)


@app.route("/login", methods=["GET", "POST"])
def login():
    session.clear()

    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""

        if not username:
            return apology("must provide username", 403)
        if not password:
            return apology("must provide password", 403)

        limiter_key = f"{request.remote_addr}:{username.lower()}"
        if login_limiter.is_locked(limiter_key):
            return apology("too many failed attempts, try again later", 429)

        rows = db.execute("SELECT * FROM users WHERE username = ?", username)

        if len(rows) != 1 or not check_password_hash(rows[0]["hash"], password):
            login_limiter.record_failure(limiter_key)
            return apology("invalid username and/or password", 403)

        login_limiter.reset(limiter_key)
        session["user_id"] = rows[0]["id"]
        return redirect("/")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username, error = validate_username(request.form.get("username"))
        if error:
            return apology(error)

        password, error = validate_password(request.form.get("password"), request.form.get("confirmation"))
        if error:
            return apology(error)

        security_answer, error = validate_security_answer(request.form.get("security_answer"))
        if error:
            return apology(error)

        hash = generate_password_hash(password)
        security_hash = generate_password_hash(security_answer)

        try:
            db.execute("INSERT INTO users (username, hash, security_answer) VALUES (?, ?, ?)",
                       username, hash, security_hash)
        except Exception:
            return apology("username already exists")

        return redirect("/login")

    return render_template("register.html")


@app.route("/reset", methods=["GET", "POST"])
def reset():
    """Allow user to reset password using security answer verification"""
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        if not username:
            return apology("must provide username")

        security_answer, error = validate_security_answer(request.form.get("security_answer"))
        if error:
            return apology(error)

        password, error = validate_password(request.form.get("password"), request.form.get("confirmation"))
        if error:
            return apology(error)

        limiter_key = f"{request.remote_addr}:{username.lower()}"
        if reset_limiter.is_locked(limiter_key):
            return apology("too many failed attempts, try again later", 429)

        user = db.execute("SELECT * FROM users WHERE username = ?", username)

        # A single generic error for both an unknown username and a wrong
        # answer avoids confirming which accounts exist.
        if not user or not check_password_hash(user[0]["security_answer"], security_answer):
            reset_limiter.record_failure(limiter_key)
            return apology("invalid username and/or security answer", 403)

        reset_limiter.reset(limiter_key)
        hash = generate_password_hash(password)
        db.execute("UPDATE users SET hash = ? WHERE id = ?", hash, user[0]["id"])

        return redirect("/login")

    return render_template("reset.html")


@app.route("/delete_account", methods=["POST"])
@login_required
def delete_account():
    """Delete user account and all associated transactions"""
    user_id = session["user_id"]

    db.execute("DELETE FROM transactions WHERE user_id = ?", user_id)
    db.execute("DELETE FROM users WHERE id = ?", user_id)

    session.clear()
    return redirect("/register")


@app.route("/add", methods=["GET", "POST"])
@login_required
def add():
    if request.method == "POST":
        values, error = validate_transaction(
            request.form.get("type"),
            request.form.get("category"),
            request.form.get("amount"),
            request.form.get("description"),
            request.form.get("date"),
        )
        if error:
            return apology(error)

        type, category, amount, description, date = values

        db.execute(
            "INSERT INTO transactions (user_id, type, category, amount, description, date) VALUES (?, ?, ?, ?, ?, ?)",
            session["user_id"], type, category, amount, description, date
        )

        return redirect("/")

    return render_template("add.html")


@app.route("/history")
@login_required
def history():
    transactions = db.execute(
        "SELECT * FROM transactions WHERE user_id = ? ORDER BY date DESC",
        session["user_id"]
    )
    return render_template("history.html", transactions=transactions)


@app.route("/delete/<int:id>", methods=["POST"])
@login_required
def delete(id):
    db.execute("DELETE FROM transactions WHERE id = ? AND user_id = ?", id, session["user_id"])
    return redirect("/history")


@app.route("/rules", methods=["GET", "POST"])
@login_required
def rules():
    transactions = db.execute(
        "SELECT * FROM transactions WHERE user_id = ?", session["user_id"]
    )

    income = 0
    expenses = 0
    for t in transactions:
        if t["type"] == "Income":
            income += t["amount"]
        else:
            expenses += t["amount"]

    needs = income * 0.50
    wants = income * 0.30
    savings = income * 0.20
    emergency_min = expenses * 3
    emergency_max = expenses * 6
    retirement_needed = expenses * 25

    return render_template("rules.html",
                           income=income,
                           expenses=expenses,
                           balance=income - expenses,
                           needs=needs,
                           wants=wants,
                           savings=savings,
                           emergency_min=emergency_min,
                           emergency_max=emergency_max,
                           retirement_needed=retirement_needed)
