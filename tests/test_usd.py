import pytest


@pytest.mark.parametrize(
    "value, expected",
    [
        (0, "$0.00"),
        (None, "$0.00"),
        (1, "$1.00"),
        (1234.5, "$1,234.50"),
        (1234567.891, "$1,234,567.89"),
        (-42.5, "$-42.50"),
    ],
)
def test_usd_formats_value(app_module, value, expected):
    assert app_module.usd(value) == expected


def test_usd_registered_as_jinja_filter(app_module):
    assert app_module.app.jinja_env.filters["usd"] is app_module.usd
