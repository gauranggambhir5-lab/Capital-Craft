import math
import re
import time
from datetime import datetime
from functools import wraps
from threading import Lock

from flask import redirect, render_template, session

ALLOWED_TYPES = {"Income", "Expense"}

ALLOWED_CATEGORIES = {
    "Salary", "Freelance", "Investment", "Food", "Transport",
    "Rent", "Shopping", "Entertainment", "Bills", "Other",
}

MAX_AMOUNT = 1_000_000_000
MAX_DESCRIPTION_LENGTH = 200
MAX_SECURITY_ANSWER_LENGTH = 200
MAX_PASSWORD_LENGTH = 128
MIN_PASSWORD_LENGTH = 8
USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9._-]{3,32}$")

# Failed attempts allowed per identity before a temporary lockout, and the
# length of that lockout in seconds.
MAX_ATTEMPTS = 5
LOCKOUT_SECONDS = 300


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


class RateLimiter:
    """In-memory counter that locks an identity out after repeated failures."""

    def __init__(self, max_attempts=MAX_ATTEMPTS, lockout_seconds=LOCKOUT_SECONDS):
        self.max_attempts = max_attempts
        self.lockout_seconds = lockout_seconds
        self._attempts = {}
        self._lock = Lock()

    def is_locked(self, key):
        with self._lock:
            count, first_seen = self._attempts.get(key, (0, 0.0))
            if count < self.max_attempts:
                return False
            if time.time() - first_seen >= self.lockout_seconds:
                self._attempts.pop(key, None)
                return False
            return True

    def record_failure(self, key):
        now = time.time()
        with self._lock:
            count, first_seen = self._attempts.get(key, (0, now))
            if now - first_seen >= self.lockout_seconds:
                count, first_seen = 0, now
            self._attempts[key] = (count + 1, first_seen)

    def reset(self, key):
        with self._lock:
            self._attempts.pop(key, None)


def validate_username(username):
    """Return (username, error) with the username normalized."""
    username = (username or "").strip()
    if not username:
        return None, "must provide username"
    if not USERNAME_PATTERN.match(username):
        return None, "username must be 3-32 characters using letters, digits, dot, dash or underscore"
    return username, None


def validate_password(password, confirmation):
    """Return (password, error) after enforcing a minimum password policy."""
    password = password or ""
    if not password:
        return None, "must provide password"
    if password != (confirmation or ""):
        return None, "passwords do not match"
    if len(password) < MIN_PASSWORD_LENGTH:
        return None, f"password must be at least {MIN_PASSWORD_LENGTH} characters"
    if len(password) > MAX_PASSWORD_LENGTH:
        return None, f"password must be at most {MAX_PASSWORD_LENGTH} characters"
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return None, "password must contain at least one letter and one digit"
    return password, None


def validate_security_answer(answer):
    """Return (normalized_answer, error)."""
    answer = (answer or "").strip()
    if not answer:
        return None, "must provide security answer"
    if len(answer) > MAX_SECURITY_ANSWER_LENGTH:
        return None, "security answer is too long"
    return answer.lower(), None


def validate_transaction(type_, category, amount, description, date):
    """Validate transaction fields, returning (values, error)."""
    if type_ not in ALLOWED_TYPES:
        return None, "invalid transaction type"
    if category not in ALLOWED_CATEGORIES:
        return None, "invalid category"

    try:
        amount = float(amount)
    except (TypeError, ValueError):
        return None, "invalid amount"
    if not math.isfinite(amount):
        return None, "invalid amount"
    if amount <= 0:
        return None, "amount must be positive"
    if amount > MAX_AMOUNT:
        return None, "amount is too large"
    amount = round(amount, 2)

    description = (description or "").strip()
    if len(description) > MAX_DESCRIPTION_LENGTH:
        return None, f"description must be at most {MAX_DESCRIPTION_LENGTH} characters"

    try:
        parsed_date = datetime.strptime((date or "").strip(), "%Y-%m-%d")
    except ValueError:
        return None, "date must be in YYYY-MM-DD format"
    if not 1900 <= parsed_date.year <= 2200:
        return None, "date is out of range"

    return (type_, category, amount, description, parsed_date.strftime("%Y-%m-%d")), None
