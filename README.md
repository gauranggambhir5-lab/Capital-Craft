# CAPITAL CRAFT
#### Video Demo: https://youtu.be/O9iz6dALO2M
#### Description:

**Capital Craft** is a personal finance management and wealth-tracking web app that I built as my final project for CS50x. I developed it using Python, Flask, SQLite3, HTML, CSS, JavaScript, and Bootstrap 5. The goal of the app is to give users a simple, secure place to log their daily transactions, view their monthly cash flow through visual charts, evaluate their spending habits using standard budgeting rules, and easily manage their account settings.

---

## Background and Motivation

When I started thinking about what to build for my final project, I realized how annoying it is to track personal finances using spreadsheets or bloated mobile apps that constantly push ads and subscription plans. I wanted to build something clean, fast, and privacy-first.

My goal with Capital Craft was to strip away all the unnecessary noise and focus on what actually matters: giving users quick data entry, clear visual feedback on where their money goes every month, and helpful tools like the 50/30/20 rule to keep their spending on track.

---

## What the App Does (Feature Breakdown)

### 1. Account Management & Security
* **Registration & Password Hashing:** Users can create an account on the `/register` page. I made sure never to store passwords in plain text—instead, I used Werkzeug's `generate_password_hash` to store secure hashes in the database.
* **Security Question Password Reset:** Setting up an email server with API keys felt overly complex and prone to breaking in local environments. Instead, I let users set a security question during signup. That way, if they forget their password, they can safely reset it on the `/reset` page without needing external email services.
* **Account Deletion:** I wanted users to have full control over their data. From the top navigation bar, users can delete their entire account. Doing this automatically clears their session and deletes all of their saved transactions and profile data from the database.

### 2. Dashboard & Monthly Charts
* **Summary Cards:** Right when you log in, the main dashboard (`/`) gives you a quick snapshot of your Total Income, Total Expenses, and Net Balance. I wrote a custom Jinja filter (`usd`) to format all numbers cleanly into standard currency values.
* **Monthly Trends Chart:** To help users spot trends over time, I integrated Chart.js on the dashboard. The backend groups transactions by month (`YYYY-MM`) and sends the data over to the frontend to render an interactive bar chart comparing income vs. expenses.
* **Recent Activity:** Beneath the chart, there's a table showing the 5 most recent transactions with green and red badges so you can review recent spending at a glance.

### 3. Transaction Tracking
* **Adding Entries (`/add`):** Users can easily log new income or expense items with standard fields like amount, category, date, and an optional description.
* **Full History (`/history`):** A dedicated page showing every transaction ever logged in reverse chronological order. I also added a simple delete button for each row so users can remove accidental entries.

### 4. Financial Health & Rules (`/rules`)
* **50/30/20 Budgeting Rule:** I wanted to add something extra beyond basic tracking. The rules page automatically calculates how your income should ideally be divided up based on the popular 50/30/20 framework (50% Needs, 30% Wants, 20% Savings).
* **Emergency & Retirement Targets:** Based on your actual monthly expense levels, the app calculates how much money you should aim to hold in a 3-to-6 month emergency fund, as well as long-term targets.

---

## File Structure

```text
project/
├── app.py
├── capital.db
├── helpers.py
├── static/
│   └── styles.css
└── templates/
    ├── add.html
    ├── apology.html
    ├── history.html
    ├── index.html
    ├── layout.html
    ├── login.html
    ├── register.html
    ├── reset.html
    └── rules.html
```

---

## Running Locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Signs session cookies; keep it secret and stable across restarts.
export SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
# Set this when serving over HTTPS so the session cookie is Secure-only.
# export SESSION_COOKIE_SECURE=true

flask run
```

`capital.db` is created automatically on first run and is intentionally not
committed, since it holds user password hashes and personal transaction data.
Override its location with the `DATABASE_PATH` environment variable.
