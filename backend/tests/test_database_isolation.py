import pytest

from backend.tests._database_isolation import (
    DatabaseConfigurationError,
    assert_libpq_environment_isolated,
    configure_test_database_environment,
    development_database_urls,
    require_test_database_url,
    validate_test_database_url,
)


def test_missing_test_database_url_is_rejected():
    with pytest.raises(DatabaseConfigurationError, match="TEST_DATABASE_URL is required"):
        validate_test_database_url(None)


def test_test_database_url_must_be_local_and_explicitly_named():
    with pytest.raises(DatabaseConfigurationError, match="PostgreSQL"):
        validate_test_database_url("sqlite://")

    with pytest.raises(DatabaseConfigurationError, match="localhost or a loopback"):
        validate_test_database_url(
            "postgresql://tester@shared.example.test/training_test"
        )

    with pytest.raises(DatabaseConfigurationError, match="end in '_test'"):
        validate_test_database_url(
            "postgresql://tester@localhost/training_management"
        )

    with pytest.raises(DatabaseConfigurationError, match="must not include query"):
        validate_test_database_url(
            "postgresql://tester@localhost/training_test?hostaddr=127.0.0.1"
        )


@pytest.mark.parametrize(
    "query",
    ["host=localhost", "port=5432", "dbname=other", "service=test",
     "servicefile=example", "sslmode=require", "options=-c%20search_path%3Dpublic"],
)
def test_all_test_url_query_options_are_rejected(query):
    with pytest.raises(DatabaseConfigurationError, match="must not include query"):
        validate_test_database_url(
            f"postgresql://tester@localhost/training_test?{query}"
        )


@pytest.mark.parametrize("host", ["localhost", "localhost.", "LOCALHOST.", "127.0.0.1"])
def test_localhost_aliases_are_canonicalized_to_explicit_ipv4_and_port(host):
    result = validate_test_database_url(
        f"postgresql://tester@{host}/training_test"
    )

    assert result == "postgresql://tester@127.0.0.1:5432/training_test"


def test_test_database_url_cannot_match_development_target():
    with pytest.raises(DatabaseConfigurationError, match="matches a configured"):
        validate_test_database_url(
            "postgresql://test_user@127.0.0.1:5432/training_test",
            ("postgresql://dev_user@localhost:5432/training_test",),
        )


@pytest.mark.parametrize(
    "development_url",
    [
        "postgresql://dev@localhost.:5432/training_test",
        "postgresql://dev@other-host:9999/training_test",
        "postgresql://dev@localhost/other?dbname=training_test",
    ],
)
def test_development_database_name_is_rejected_even_with_different_destinations(
    development_url,
):
    with pytest.raises(DatabaseConfigurationError, match="matches a configured"):
        validate_test_database_url(
            "postgresql://tester@localhost:55432/training_test",
            (development_url,),
        )


def test_development_service_configuration_cannot_be_compared_safely():
    with pytest.raises(DatabaseConfigurationError, match="Unable to verify"):
        validate_test_database_url(
            "postgresql://tester@localhost/training_test",
            ("postgresql:///?service=development",),
        )


@pytest.mark.parametrize(
    "key",
    [
        "PGHOST", "PGHOSTADDR", "PGPORT", "PGDATABASE", "PGUSER", "PGPASSWORD",
        "PGPASSFILE", "PGOPTIONS", "PGSSLMODE", "PGSSLROOTCERT", "PGSSLCERT",
        "PGSSLKEY", "PGSERVICE", "PGSERVICEFILE", "PGSYSCONFDIR",
        "PGCONNECT_TIMEOUT", "PGAPPNAME", "PGCHANNELBINDING",
        "PGTARGETSESSIONATTRS", "PGLOADBALANCEHOSTS", "pgfutureoption",
    ],
)
def test_bootstrap_clears_all_inherited_libpq_settings(tmp_path, key):
    environment = {
        "TEST_DATABASE_URL": "postgresql://tester@localhost/training_test",
        key: "untrusted-setting",
    }

    configure_test_database_environment(environment, repository_root=tmp_path)

    assert key not in environment
    assert_libpq_environment_isolated(environment)
    assert environment["DATABASE_URL"].endswith("@127.0.0.1:5432/training_test")


def test_reintroduced_libpq_settings_are_rejected_before_probe(tmp_path):
    environment = {
        "TEST_DATABASE_URL": "postgresql://tester@localhost/training_test",
    }
    configure_test_database_environment(environment, repository_root=tmp_path)
    environment["PGHOSTADDR"] = "untrusted-setting"

    with pytest.raises(DatabaseConfigurationError, match="must not be set"):
        require_test_database_url(environment, repository_root=tmp_path)


def test_changed_test_url_is_rejected_after_bootstrap(tmp_path):
    environment = {
        "TEST_DATABASE_URL": "postgresql://tester@localhost/training_test",
    }
    configure_test_database_environment(environment, repository_root=tmp_path)
    environment["TEST_DATABASE_URL"] = "postgresql://tester@localhost/other_test"

    with pytest.raises(DatabaseConfigurationError, match="changed after"):
        require_test_database_url(environment, repository_root=tmp_path)


@pytest.mark.parametrize(
    "development_source",
    ["process_url", "dotenv_url", "backend_dotenv", "postgres_fallback", "both"],
)
def test_bootstrap_rejects_a_test_url_matching_development_configuration(
    tmp_path,
    development_source,
):
    test_url = "postgresql://tester@localhost:5432/training_test"
    environment = {"TEST_DATABASE_URL": test_url}

    if development_source == "process_url":
        environment["DATABASE_URL"] = (
            "postgresql://developer@127.0.0.1:5432/training_test"
        )
    elif development_source in {"dotenv_url", "backend_dotenv"}:
        dotenv_dir = tmp_path
        if development_source == "backend_dotenv":
            dotenv_dir = tmp_path / "backend"
            dotenv_dir.mkdir()
        (dotenv_dir / ".env").write_text(
            "DATABASE_URL=postgresql://developer@localhost:5432/training_test\n",
            encoding="utf-8",
        )
    else:
        if development_source == "both":
            environment["DATABASE_URL"] = (
                "postgresql://developer@localhost:5432/other_database"
            )
        environment.update({
            "POSTGRES_USER": "developer",
            "POSTGRES_PASSWORD": "fake-password",
            "POSTGRES_DB": "training_test",
        })

    with pytest.raises(DatabaseConfigurationError, match="matches a configured"):
        configure_test_database_environment(environment, repository_root=tmp_path)

    assert environment["DATABASE_URL"] == "sqlite://"


def test_test_database_url_accepts_a_distinct_local_disposable_target():
    result = validate_test_database_url(
        "postgresql+psycopg2://tester@localhost:5432/training_management_test",
        ("postgresql://developer@localhost:5432/training_management",),
    )

    assert result.endswith("@127.0.0.1:5432/training_management_test")


def test_development_database_urls_include_dotenv_and_postgres_fallback(tmp_path):
    (tmp_path / ".env").write_text(
        "POSTGRES_USER=dev_user\n"
        "POSTGRES_PASSWORD=dev_password\n"
        "POSTGRES_DB=training_management\n",
        encoding="utf-8",
    )

    urls = development_database_urls(environ={}, repository_root=tmp_path)

    assert any(url.endswith("/training_management") for url in urls)


def test_missing_configuration_forces_application_database_to_sqlite(tmp_path):
    environment = {
        "DATABASE_URL": "postgresql://developer@localhost/training_management",
        "POSTGRES_USER": "developer",
        "POSTGRES_PASSWORD": "not-a-real-password",
        "POSTGRES_DB": "training_management",
    }

    configure_test_database_environment(environment, repository_root=tmp_path)

    assert environment["DATABASE_URL"] == "sqlite://"
    assert environment["PYTHON_DOTENV_DISABLED"] == "1"
    assert all(
        key not in environment
        for key in ("POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB")
    )


def test_configured_test_url_is_selected_before_application_imports(tmp_path):
    test_url = "postgresql+psycopg2://tester@localhost:5432/training_management_test"
    environment = {"TEST_DATABASE_URL": test_url}

    configure_test_database_environment(environment, repository_root=tmp_path)

    assert environment["DATABASE_URL"].endswith(
        "@127.0.0.1:5432/training_management_test"
    )
    assert require_test_database_url(
        environment, repository_root=tmp_path
    ) == environment["DATABASE_URL"]
