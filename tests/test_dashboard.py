from contextlib import contextmanager

import pytest
from flask import template_rendered


@contextmanager
def captured_context(app):
    contexts = []

    def record(sender, template, context, **extra):
        contexts.append(context)

    template_rendered.connect(record, app)
    try:
        yield contexts
    finally:
        template_rendered.disconnect(record, app)


def insert(db, user_id, type, amount, date, category="General"):
    db.execute(
        "INSERT INTO transactions (user_id, type, category, amount, description, date)"
        " VALUES (?, ?, ?, ?, '', ?)",
        user_id, type, category, amount, date,
    )


def test_index_with_no_transactions(app_module, logged_in_client):
    with captured_context(app_module.app) as contexts:
        assert logged_in_client.get("/").status_code == 200
    context = contexts[0]
    assert context["income"] == 0
    assert context["expenses"] == 0
    assert context["balance"] == 0
    assert context["recent"] == []
    assert context["months"] == []
    assert context["income_data"] == []
    assert context["expense_data"] == []


def test_index_aggregates_totals_and_monthly_series(app_module, logged_in_client, db, user):
    user_id, _, _ = user
    insert(db, user_id, "Income", 1000, "2024-01-05")
    insert(db, user_id, "Income", 500, "2024-01-20")
    insert(db, user_id, "Expense", 200, "2024-01-10")
    insert(db, user_id, "Expense", 300.5, "2024-03-02")

    with captured_context(app_module.app) as contexts:
        logged_in_client.get("/")
    context = contexts[0]

    assert context["income"] == pytest.approx(1500)
    assert context["expenses"] == pytest.approx(500.5)
    assert context["balance"] == pytest.approx(999.5)
    assert context["months"] == ["2024-01", "2024-03"]
    assert context["income_data"] == pytest.approx([1500, 0])
    assert context["expense_data"] == pytest.approx([200, 300.5])


def test_index_shows_five_most_recent_transactions(app_module, logged_in_client, db, user):
    user_id, _, _ = user
    for day in range(1, 8):
        insert(db, user_id, "Expense", day, f"2024-01-{day:02d}", category=f"Cat{day}")

    with captured_context(app_module.app) as contexts:
        logged_in_client.get("/")
    recent = contexts[0]["recent"]

    assert [t["category"] for t in recent] == ["Cat7", "Cat6", "Cat5", "Cat4", "Cat3"]


def test_index_ignores_other_users_transactions(app_module, logged_in_client, db, user):
    other_id = db.execute(
        "INSERT INTO users (username, hash, security_answer) VALUES ('frank', 'x', 'y')"
    )
    insert(db, other_id, "Income", 999, "2024-01-01")

    with captured_context(app_module.app) as contexts:
        logged_in_client.get("/")
    assert contexts[0]["income"] == 0


def test_rules_computes_budget_targets(app_module, logged_in_client, db, user):
    user_id, _, _ = user
    insert(db, user_id, "Income", 4000, "2024-01-01")
    insert(db, user_id, "Expense", 1000, "2024-01-02")

    with captured_context(app_module.app) as contexts:
        assert logged_in_client.get("/rules").status_code == 200
    context = contexts[0]

    assert context["income"] == pytest.approx(4000)
    assert context["expenses"] == pytest.approx(1000)
    assert context["balance"] == pytest.approx(3000)
    assert context["needs"] == pytest.approx(2000)
    assert context["wants"] == pytest.approx(1200)
    assert context["savings"] == pytest.approx(800)
    assert context["emergency_min"] == pytest.approx(3000)
    assert context["emergency_max"] == pytest.approx(6000)
    assert context["retirement_needed"] == pytest.approx(25000)


def test_rules_with_no_transactions_is_all_zero(app_module, logged_in_client):
    with captured_context(app_module.app) as contexts:
        logged_in_client.get("/rules")
    context = contexts[0]
    assert all(
        context[key] == 0
        for key in [
            "income", "expenses", "balance", "needs", "wants", "savings",
            "emergency_min", "emergency_max", "retirement_needed",
        ]
    )


def test_rules_accepts_post(logged_in_client):
    assert logged_in_client.post("/rules").status_code == 200
