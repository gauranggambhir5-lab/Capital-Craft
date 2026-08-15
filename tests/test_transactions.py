import pytest


def insert(db, user_id, type="Expense", category="Food", amount=10, date="2024-01-01", description=""):
    return db.execute(
        "INSERT INTO transactions (user_id, type, category, amount, description, date)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        user_id, type, category, amount, description, date,
    )


def test_add_page_renders(logged_in_client):
    assert logged_in_client.get("/add").status_code == 200


def test_add_stores_transaction(logged_in_client, db, user):
    user_id, _, _ = user
    response = logged_in_client.post(
        "/add",
        data={
            "type": "Income",
            "category": "Salary",
            "amount": "1500.75",
            "description": "January pay",
            "date": "2024-01-31",
        },
    )
    assert response.status_code == 302
    assert response.headers["Location"] == "/"

    rows = db.execute("SELECT * FROM transactions WHERE user_id = ?", user_id)
    assert len(rows) == 1
    assert rows[0]["type"] == "Income"
    assert rows[0]["category"] == "Salary"
    assert rows[0]["amount"] == pytest.approx(1500.75)
    assert rows[0]["description"] == "January pay"
    assert rows[0]["date"] == "2024-01-31"


def test_add_allows_empty_description(logged_in_client, db, user):
    user_id, _, _ = user
    logged_in_client.post(
        "/add",
        data={"type": "Expense", "category": "Food", "amount": "5", "date": "2024-02-01"},
    )
    rows = db.execute("SELECT * FROM transactions WHERE user_id = ?", user_id)
    assert len(rows) == 1
    assert not rows[0]["description"]


@pytest.mark.parametrize(
    "missing",
    ["type", "category", "amount", "date"],
)
def test_add_requires_all_mandatory_fields(logged_in_client, db, missing):
    data = {"type": "Expense", "category": "Food", "amount": "5", "date": "2024-01-01"}
    del data[missing]
    response = logged_in_client.post("/add", data=data)
    assert response.status_code == 400
    assert b"Please-fill-all-required-fields" in response.data
    assert db.execute("SELECT * FROM transactions") == []


@pytest.mark.parametrize(
    "amount, expected",
    [("0", b"Amount-must-be-positive"), ("-3", b"Amount-must-be-positive"), ("abc", b"Invalid-amount")],
)
def test_add_rejects_invalid_amount(logged_in_client, db, amount, expected):
    response = logged_in_client.post(
        "/add",
        data={"type": "Expense", "category": "Food", "amount": amount, "date": "2024-01-01"},
    )
    assert response.status_code == 400
    assert expected in response.data
    assert db.execute("SELECT * FROM transactions") == []


def test_history_lists_only_own_transactions_newest_first(logged_in_client, db, user, app_module):
    user_id, _, _ = user
    other_id = db.execute(
        "INSERT INTO users (username, hash, security_answer) VALUES ('dave', 'x', 'y')"
    )
    insert(db, user_id, category="Older", date="2024-01-01")
    insert(db, user_id, category="Newer", date="2024-03-01")
    insert(db, other_id, category="Foreign", date="2024-02-01")

    response = logged_in_client.get("/history")
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "Foreign" not in body
    assert body.index("Newer") < body.index("Older")


def test_delete_removes_own_transaction(logged_in_client, db, user):
    user_id, _, _ = user
    transaction_id = insert(db, user_id)

    response = logged_in_client.get(f"/delete/{transaction_id}")
    assert response.status_code == 302
    assert response.headers["Location"] == "/history"
    assert db.execute("SELECT * FROM transactions WHERE id = ?", transaction_id) == []


def test_delete_ignores_other_users_transaction(logged_in_client, db, user):
    other_id = db.execute(
        "INSERT INTO users (username, hash, security_answer) VALUES ('erin', 'x', 'y')"
    )
    transaction_id = insert(db, other_id)

    response = logged_in_client.get(f"/delete/{transaction_id}")
    assert response.status_code == 302
    assert len(db.execute("SELECT * FROM transactions WHERE id = ?", transaction_id)) == 1


def test_delete_rejects_non_integer_id(logged_in_client):
    assert logged_in_client.get("/delete/abc").status_code == 404
