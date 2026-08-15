import pytest
from flask import Flask
from markupsafe import escape as html_escape

from helpers import apology, login_required


@pytest.fixture
def flask_app():
    app = Flask(__name__, template_folder="../templates")
    app.config.update(TESTING=True, SECRET_KEY="test-secret")
    return app


@pytest.mark.parametrize(
    "message, expected",
    [
        ("nope", "nope"),
        ("must provide username", "must-provide-username"),
        ("a-b", "a--b"),
        ("a_b", "a__b"),
        ("what?", "what~q"),
        ("50%", "50~p"),
        ("#1", "~h1"),
        ("a/b", "a~sb"),
        ('say "hi"', "say-''hi''"),
        ("_ ?", "__-~q"),
    ],
)
def test_apology_escapes_message(flask_app, message, expected):
    with flask_app.test_request_context("/"):
        body, code = apology(message)
    assert str(html_escape(expected)) in body
    assert code == 400


def test_apology_uses_given_status_code(flask_app):
    with flask_app.test_request_context("/"):
        body, code = apology("invalid username and/or password", 403)
    assert code == 403
    assert "403" in body


def test_login_required_redirects_anonymous_user(flask_app):
    @login_required
    def view():
        return "secret"

    with flask_app.test_request_context("/"):
        response = view()
    assert response.status_code == 302
    assert response.headers["Location"] == "/login"


def test_login_required_passes_through_arguments(flask_app):
    @login_required
    def view(value, keyword=None):
        return f"{value}-{keyword}"

    with flask_app.test_request_context("/") as ctx:
        ctx.session["user_id"] = 1
        assert view("a", keyword="b") == "a-b"


def test_login_required_preserves_function_metadata():
    @login_required
    def my_view():
        """Docstring."""

    assert my_view.__name__ == "my_view"
    assert my_view.__doc__ == "Docstring."
