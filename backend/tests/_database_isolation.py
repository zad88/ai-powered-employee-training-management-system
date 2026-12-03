from __future__ import annotations

import os
import re
from collections.abc import Mapping, MutableMapping, Sequence
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
POSTGRES_ENV_KEYS = ("POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB")
LOCAL_POSTGRES_HOSTS = {"localhost", "127.0.0.1", "::1"}
TEST_DATABASE_NAME_SUFFIXES = ("_test", "-test")
PYTEST_DATABASE_OVERRIDE = "_TRAINING_SYSTEM_PYTEST_DATABASE_OVERRIDE"


class DatabaseConfigurationError(ValueError):
    pass


def _configuration_database_urls(
    values: Mapping[str, str | None],
) -> tuple[str, ...]:
    urls: list[str] = []
    database_url = values.get("DATABASE_URL")
    if database_url:
        urls.append(database_url)

    user, password, database = (values.get(key) for key in POSTGRES_ENV_KEYS)
    urls.append(
        URL.create(
            "postgresql+psycopg2",
            username=str(user),
            password=str(password),
            host="localhost",
            port=5432,
            database=str(database),
        ).render_as_string(hide_password=False)
    )
    return tuple(urls)


def development_database_urls(
    environ: Mapping[str, str] | None = None,
    repository_root: Path = REPOSITORY_ROOT,
) -> tuple[str, ...]:
    environment = dict(os.environ if environ is None else environ)
    configurations: list[Mapping[str, str | None]] = [environment]

    for path in (repository_root / ".env", repository_root / "backend" / ".env"):
        if path.is_file():
            file_values = dotenv_values(path)
            configurations.append(file_values)
            configurations.append({**file_values, **environment})

    urls = {
        url
        for configuration in configurations
        for url in _configuration_database_urls(configuration)
    }
    return tuple(sorted(urls))


def _development_database_name(database_url: str) -> str | None:
    try:
        parsed_url = make_url(database_url)
        driver = parsed_url.drivername.partition("+")[0].lower()
        if driver in {"postgres", "postgresql"}:
            if {"service", "servicefile"}.intersection(parsed_url.query):
                raise DatabaseConfigurationError(
                    "Unable to verify that TEST_DATABASE_URL is separate from development databases."
                )
            database = parsed_url.query.get("dbname", parsed_url.database)
            if not isinstance(database, str) or not database:
                raise DatabaseConfigurationError(
                    "Unable to verify that TEST_DATABASE_URL is separate from development databases."
                )
            return database.casefold()
    except (ArgumentError, TypeError, ValueError):
        raise DatabaseConfigurationError(
            "Unable to verify that TEST_DATABASE_URL is separate from development databases."
        ) from None

    return None


def validate_test_database_url(
    test_database_url: str | None,
    development_urls: Sequence[str] = (),
) -> str:
    if not test_database_url or not test_database_url.strip():
        raise DatabaseConfigurationError(
            "TEST_DATABASE_URL is required for the database connection check."
        )

    try:
        parsed_url = make_url(test_database_url.strip())
    except (ArgumentError, TypeError, ValueError):
        raise DatabaseConfigurationError(
            "TEST_DATABASE_URL must be a valid SQLAlchemy database URL."
        ) from None

    if parsed_url.drivername.lower() not in {
        "postgresql",
        "postgresql+psycopg2",
    }:
        raise DatabaseConfigurationError(
            "TEST_DATABASE_URL must point to a local disposable PostgreSQL database."
        )

    host = (parsed_url.host or "").lower().rstrip(".")
    if host not in LOCAL_POSTGRES_HOSTS:
        raise DatabaseConfigurationError(
            "TEST_DATABASE_URL must use localhost or a loopback address."
        )

    if parsed_url.query:
        raise DatabaseConfigurationError(
            "TEST_DATABASE_URL must not include query options."
        )

    database = parsed_url.database or ""
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_-]*", database) or (
        database.casefold() != "test"
        and not database.casefold().endswith(TEST_DATABASE_NAME_SUFFIXES)
    ):
        raise DatabaseConfigurationError(
            "The TEST_DATABASE_URL database name must be 'test' or end in "
            "'_test' or '-test' and contain only letters, digits, underscores, "
            "or hyphens."
        )

    if parsed_url.port is not None and not 1 <= parsed_url.port <= 65535:
        raise DatabaseConfigurationError("TEST_DATABASE_URL has an invalid port.")

    for development_url in development_urls:
        if _development_database_name(development_url) == database.casefold():
            raise DatabaseConfigurationError(
                "TEST_DATABASE_URL matches a configured development database name."
            )

    return parsed_url.set(
        host="::1" if host == "::1" else "127.0.0.1",
        port=parsed_url.port or 5432,
    ).render_as_string(hide_password=False)


def assert_libpq_environment_isolated(environ: Mapping[str, str]) -> None:
    if any(key.upper().startswith("PG") for key in environ):
        raise DatabaseConfigurationError(
            "PostgreSQL client environment variables must not be set during tests."
        )


def require_test_database_url(
    environ: Mapping[str, str] | None = None,
    repository_root: Path = REPOSITORY_ROOT,
) -> str:
    environment = dict(os.environ if environ is None else environ)
    assert_libpq_environment_isolated(environment)
    if environment.get(PYTEST_DATABASE_OVERRIDE) == "1":
        validated_url = validate_test_database_url(environment.get("TEST_DATABASE_URL"))
        if environment.get("DATABASE_URL") != validated_url:
            raise DatabaseConfigurationError(
                "TEST_DATABASE_URL changed after the test database was configured."
            )
        environment.pop("DATABASE_URL", None)

    return validate_test_database_url(
        environment.get("TEST_DATABASE_URL"),
        development_database_urls(environment, repository_root),
    )


def configure_test_database_environment(
    environ: MutableMapping[str, str] | None = None,
    repository_root: Path = REPOSITORY_ROOT,
) -> None:
    environment = os.environ if environ is None else environ
    test_database_url = environment.get("TEST_DATABASE_URL")
    development_urls = development_database_urls(environment, repository_root)

    environment["PYTHON_DOTENV_DISABLED"] = "1"
    environment["DATABASE_URL"] = "sqlite://"
    environment.pop(PYTEST_DATABASE_OVERRIDE, None)
    for key in list(environment):
        if key in POSTGRES_ENV_KEYS or key.upper().startswith("PG"):
            del environment[key]

    if test_database_url:
        validated_url = validate_test_database_url(
            test_database_url,
            development_urls,
        )
        environment["DATABASE_URL"] = validated_url
        environment[PYTEST_DATABASE_OVERRIDE] = "1"
