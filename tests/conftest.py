import pytest


def pytest_addoption(parser: pytest.Parser):
    parser.addoption(
        "--cpu",
        action="store_false",
        dest="accelerated",
        help="disable hardware acceleration",
    )
