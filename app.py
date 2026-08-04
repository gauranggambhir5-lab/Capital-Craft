from collections import defaultdict
from cs50 import SQL
from flask import Flask, flash, redirect, render_template, request, session
from flask_session import Session
from werkzeug.security import check_password_hash, generate_password_hash
from helpers import apology, login_required

app = Flask(__name__)

# Custom Jinja filter to format values as USD with commas and 2 decimals


def usd(value):
    """Format value as USD with commas."""
    if value is None:
        value = 0
    return f"${value:,.2f}"


app.jinja_env.filters["usd"] = usd

app.config["SESSION_PERMANENT"] = False
app.config["SESSION_TYPE"] = "filesystem"
Session(app)

db = SQL("sqlite:///capital.db")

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


@app.after_request
def after_request(response):
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Expires"] = 0
    response.headers["Pragma"] = "no-cache"
    return response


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
        if not request.form.get("username"):
            return apology("must provide username", 403)
        if not request.form.get("password"):
            return apology("must provide password", 403)

        rows = db.execute("SELECT * FROM users WHERE username = ?", request.form.get("username"))

        if len(rows) != 1 or not check_password_hash(rows[0]["hash"], request.form.get("password")):
            return apology("invalid username and/or password", 403)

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
        username = request.form.get("username")
        password = request.form.get("password")
        confirmation = request.form.get("confirmation")
        security_answer = request.form.get("security_answer")

        if not username:
            return apology("must provide username")
        if not password:
            return apology("must provide password")
        if password != confirmation:
            return apology("passwords do not match")
        if not security_answer:
            return apology("must provide security answer")

        hash = generate_password_hash(password)
        security_hash = generate_password_hash(security_answer.strip().lower())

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
        username = request.form.get("username")
        security_answer = request.form.get("security_answer")
        password = request.form.get("password")
        confirmation = request.form.get("confirmation")

        if not username:
            return apology("must provide username")
        if not security_answer:
            return apology("must provide security answer")
        if not password:
            return apology("must provide new password")
        if password != confirmation:
            return apology("passwords do not match")

        user = db.execute("SELECT * FROM users WHERE username = ?", username)
        if not user:
            return apology("username does not exist")

        if not check_password_hash(user[0]["security_answer"], security_answer.strip().lower()):
            return apology("incorrect security answer", 403)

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
        type = request.form.get("type")
        category = request.form.get("category")
        amount = request.form.get("amount")
        description = request.form.get("description")
        date = request.form.get("date")

        if not type or not category or not amount or not date:
            return apology("Please fill all required fields")

        try:
            amount = float(amount)
            if amount <= 0:
                return apology("Amount must be positive")
        except ValueError:
            return apology("Invalid amount")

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


@app.route("/delete/<int:id>")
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
