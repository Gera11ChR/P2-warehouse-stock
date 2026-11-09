"""Start the T6 disposable cluster before either suite imports app.config."""

import atexit

from tests.helpers.suite_database import (
    close_suite_environment,
    suite_environment,
)

suite_environment()
atexit.register(close_suite_environment)


def pytest_unconfigure() -> None:
    close_suite_environment()
