from flask import session
from werkzeug.security import check_password_hash


def test_register_page_renders(client):
    response = client.get("/register")
    assert response.status_code == 200


def test_register_creates_user_with_hashed_credentials(client, db):
    response = client.post(
        "/register",
        data={
            "username": "bob",
            "password": "pw",
            "confirmation": "pw",
            "security_answer": "  BLUE  ",
        },
    )
    assert response.status_code == 302
    assert response.headers["Location"] == "/login"

    rows = db.execute("SELECT * FROM users WHERE username = ?", "bob")
    assert len(rows) == 1
    assert rows[0]["hash"] != "pw"
    assert check_password_hash(rows[0]["hash"], "pw")
    assert check_password_hash(rows[0]["security_answer"], "blue")


def test_register_rejects_duplicate_username(client, db, user):
    _, username, _ = user
    response = client.post(
        "/register",
        data={
            "username": username,
            "password": "pw",
            "confirmation": "pw",
            "security_answer": "blue",
        },
    )
    assert response.status_code == 400
    assert b"username-already-exists" in response.data
    assert len(db.execute("SELECT * FROM users WHERE username = ?", username)) == 1


def test_register_rejects_invalid_input(client, db):
    cases = [
        ({"password": "pw", "confirmation": "pw", "security_answer": "blue"}, b"must-provide-username"),
        ({"username": "bob", "confirmation": "pw", "security_answer": "blue"}, b"must-provide-password"),
        (
            {"username": "bob", "password": "pw", "confirmation": "other", "security_answer": "blue"},
            b"passwords-do-not-match",
        ),
        ({"username": "bob", "password": "pw", "confirmation": "pw"}, b"must-provide-security-answer"),
    ]
    for data, expected in cases:
        response = client.post("/register", data=data)
        assert response.status_code == 400
        assert expected in response.data
    assert db.execute("SELECT * FROM users") == []


def test_login_page_renders(client):
    assert client.get("/login").status_code == 200


def test_login_sets_session_user_id(app_module, client, user):
    user_id, username, password = user
    response = client.post("/login", data={"username": username, "password": password})
    assert response.status_code == 302
    assert response.headers["Location"] == "/"
    assert session["user_id"] == user_id


def test_login_rejects_bad_credentials(client, user):
    _, username, _ = user
    cases = [
        ({"password": "pw"}, b"must-provide-username"),
        ({"username": username}, b"must-provide-password"),
        ({"username": username, "password": "wrong"}, b"invalid-username-and~sor-password"),
        ({"username": "nobody", "password": "pw"}, b"invalid-username-and~sor-password"),
    ]
    for data, expected in cases:
        response = client.post("/login", data=data)
        assert response.status_code == 403
        assert expected in response.data
        assert "user_id" not in session


def test_login_clears_existing_session(client, user):
    _, username, password = user
    client.post("/login", data={"username": username, "password": password})
    client.get("/login")
    assert "user_id" not in session


def test_logout_clears_session(logged_in_client):
    response = logged_in_client.get("/logout")
    assert response.status_code == 302
    assert response.headers["Location"] == "/login"
    assert "user_id" not in session


def test_reset_page_renders(client):
    assert client.get("/reset").status_code == 200


def test_reset_updates_password(client, db, user):
    user_id, username, old_password = user
    response = client.post(
        "/reset",
        data={
            "username": username,
            "security_answer": " Blue ",
            "password": "new-pw",
            "confirmation": "new-pw",
        },
    )
    assert response.status_code == 302
    assert response.headers["Location"] == "/login"

    row = db.execute("SELECT hash FROM users WHERE id = ?", user_id)[0]
    assert check_password_hash(row["hash"], "new-pw")
    assert not check_password_hash(row["hash"], old_password)


def test_reset_rejects_wrong_security_answer(client, db, user):
    user_id, username, password = user
    response = client.post(
        "/reset",
        data={
            "username": username,
            "security_answer": "red",
            "password": "new-pw",
            "confirmation": "new-pw",
        },
    )
    assert response.status_code == 403
    assert b"incorrect-security-answer" in response.data
    row = db.execute("SELECT hash FROM users WHERE id = ?", user_id)[0]
    assert check_password_hash(row["hash"], password)


def test_reset_rejects_invalid_input(client, user):
    _, username, _ = user
    cases = [
        ({"security_answer": "blue", "password": "pw", "confirmation": "pw"}, b"must-provide-username"),
        ({"username": username, "password": "pw", "confirmation": "pw"}, b"must-provide-security-answer"),
        ({"username": username, "security_answer": "blue", "confirmation": "pw"}, b"must-provide-new-password"),
        (
            {"username": username, "security_answer": "blue", "password": "pw", "confirmation": "nope"},
            b"passwords-do-not-match",
        ),
        (
            {"username": "ghost", "security_answer": "blue", "password": "pw", "confirmation": "pw"},
            b"username-does-not-exist",
        ),
    ]
    for data, expected in cases:
        response = client.post("/reset", data=data)
        assert response.status_code == 400
        assert expected in response.data


def test_delete_account_removes_user_and_transactions(logged_in_client, db, user, app_module):
    user_id, _, _ = user
    other_id = db.execute(
        "INSERT INTO users (username, hash, security_answer) VALUES (?, ?, ?)",
        "carol",
        app_module.generate_password_hash("pw"),
        app_module.generate_password_hash("blue"),
    )
    for owner in (user_id, other_id):
        db.execute(
            "INSERT INTO transactions (user_id, type, category, amount, description, date)"
            " VALUES (?, 'Income', 'Salary', 100, '', '2024-01-01')",
            owner,
        )

    response = logged_in_client.post("/delete_account")
    assert response.status_code == 302
    assert response.headers["Location"] == "/register"
    assert "user_id" not in session

    assert db.execute("SELECT * FROM users WHERE id = ?", user_id) == []
    assert db.execute("SELECT * FROM transactions WHERE user_id = ?", user_id) == []
    assert len(db.execute("SELECT * FROM users WHERE id = ?", other_id)) == 1
    assert len(db.execute("SELECT * FROM transactions WHERE user_id = ?", other_id)) == 1


def test_protected_routes_redirect_anonymous_users(client):
    for path in ["/", "/add", "/history", "/rules", "/delete/1"]:
        response = client.get(path)
        assert response.status_code == 302
        assert response.headers["Location"] == "/login"

    for path in ["/add", "/delete_account"]:
        response = client.post(path)
        assert response.status_code == 302
        assert response.headers["Location"] == "/login"


def test_after_request_disables_caching(client):
    response = client.get("/login")
    assert response.headers["Cache-Control"] == "no-cache, no-store, must-revalidate"
    assert response.headers["Expires"] == "0"
    assert response.headers["Pragma"] == "no-cache"
