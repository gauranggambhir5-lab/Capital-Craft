from cs50 import SQL
from flask import Flask, redirect, render_template, request, session
from flask_session import Session
from werkzeug.security import check_password_hash, generate_password_hash
from helpers import (
    apology,
    fetch_transactions,
    login_required,
    missing_field,
    normalize_answer,
    summarize,
    usd,
)

app = Flask(__name__)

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
    transactions = fetch_transactions(db, session["user_id"])
    summary = summarize(transactions)

    # Get recent 5 transactions for summary list
    recent = sorted(transactions, key=lambda x: x["date"], reverse=True)[:5]

    return render_template("index.html",
                           income=summary.income,
                           expenses=summary.expenses,
                           balance=summary.balance,
                           recent=recent,
                           months=summary.months,
                           income_data=summary.income_data,
                           expense_data=summary.expense_data)


@app.route("/login", methods=["GET", "POST"])
def login():
    session.clear()

    if request.method == "POST":
        error = missing_field(request.form, [
            ("username", "must provide username"),
            ("password", "must provide password"),
        ], 403)
        if error:
            return error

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

        error = missing_field(request.form, [
            ("username", "must provide username"),
            ("password", "must provide password"),
        ])
        if error:
            return error
        if password != confirmation:
            return apology("passwords do not match")
        error = missing_field(request.form, [("security_answer", "must provide security answer")])
        if error:
            return error

        hash = generate_password_hash(password)
        security_hash = generate_password_hash(normalize_answer(security_answer))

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

        error = missing_field(request.form, [
            ("username", "must provide username"),
            ("security_answer", "must provide security answer"),
            ("password", "must provide new password"),
        ])
        if error:
            return error
        if password != confirmation:
            return apology("passwords do not match")

        user = db.execute("SELECT * FROM users WHERE username = ?", username)
        if not user:
            return apology("username does not exist")

        if not check_password_hash(user[0]["security_answer"], normalize_answer(security_answer)):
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

        error = missing_field(request.form, [
            (field, "Please fill all required fields")
            for field in ("type", "category", "amount", "date")
        ])
        if error:
            return error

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
    transactions = fetch_transactions(db, session["user_id"], order="DESC")
    return render_template("history.html", transactions=transactions)


@app.route("/delete/<int:id>")
@login_required
def delete(id):
    db.execute("DELETE FROM transactions WHERE id = ? AND user_id = ?", id, session["user_id"])
    return redirect("/history")


@app.route("/rules", methods=["GET", "POST"])
@login_required
def rules():
    summary = summarize(fetch_transactions(db, session["user_id"]))
    income = summary.income
    expenses = summary.expenses

    needs = income * 0.50
    wants = income * 0.30
    savings = income * 0.20
    emergency_min = expenses * 3
    emergency_max = expenses * 6
    retirement_needed = expenses * 25

    return render_template("rules.html",
                           income=income,
                           expenses=expenses,
                           balance=summary.balance,
                           needs=needs,
                           wants=wants,
                           savings=savings,
                           emergency_min=emergency_min,
                           emergency_max=emergency_max,
                           retirement_needed=retirement_needed)
