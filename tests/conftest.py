import importlib
import os
import sqlite3
import sys

import pytest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)


@pytest.fixture(scope="session")
def app_module(tmp_path_factory):
    """Import app.py against a throwaway database instead of the repo's capital.db.

    app.py opens "sqlite:///capital.db" relative to the working directory at
    import time, so the working directory is switched before the import.
    """
    workdir = tmp_path_factory.mktemp("capital-craft")
    sqlite3.connect(workdir / "capital.db").close()

    previous_cwd = os.getcwd()
    os.chdir(workdir)
    try:
        module = importlib.import_module("app")
        module.app.config.update(TESTING=True, SECRET_KEY="test-secret")
        yield module
    finally:
        os.chdir(previous_cwd)


@pytest.fixture
def db(app_module):
    """Empty database, so each test starts from a known state."""
    app_module.db.execute("DELETE FROM transactions")
    app_module.db.execute("DELETE FROM users")
    return app_module.db


@pytest.fixture
def client(app_module, db):
    with app_module.app.test_client() as client:
        yield client


@pytest.fixture
def user(app_module, db):
    """A registered user, returned as (id, username, password)."""
    username, password = "alice", "sup3r-secret"
    user_id = db.execute(
        "INSERT INTO users (username, hash, security_answer) VALUES (?, ?, ?)",
        username,
        app_module.generate_password_hash(password),
        app_module.generate_password_hash("blue"),
    )
    return user_id, username, password


@pytest.fixture
def logged_in_client(client, user):
    user_id, username, password = user
    client.post("/login", data={"username": username, "password": password})
    return client
