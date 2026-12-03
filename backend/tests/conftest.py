import os
import sys

import pytest

from backend.tests._database_isolation import (
    DatabaseConfigurationError,
    assert_libpq_environment_isolated,
    configure_test_database_environment,
)

if "backend.app.db.database" in sys.modules:
    raise RuntimeError(
        "Application database was imported before the pytest isolation bootstrap."
    )
os.environ["PYTHON_DOTENV_DISABLED"] = "1"
configure_test_database_environment()


def pytest_runtest_setup():
    try:
        assert_libpq_environment_isolated(os.environ)
    except DatabaseConfigurationError as error:
        pytest.fail(str(error), pytrace=False)
