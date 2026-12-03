import xmlrpc.client

import pytest
from cryptography.fernet import Fernet

import backend.app.services.odoo_client as odoo_module
from backend.app.services.odoo_client import (
    OdooAuthenticationError,
    OdooClient,
    OdooConfig,
    OdooConfigurationError,
    OdooLegacyRpcAdapter,
    OdooPermissionError,
    OdooUnavailableError,
    decrypt_odoo_api_key,
    encrypt_odoo_api_key,
    normalize_odoo_employees,
)


class MockOdooAdapter:
    name = "Mock"

    def __init__(self):
        self.fields = {
            "id": {"type": "integer"},
            "name": {"type": "char"},
            "work_email": {"type": "char"},
            "department_id": {"type": "many2one", "relation": "hr.department"},
            "job_id": {"type": "many2one", "relation": "hr.job"},
            "parent_id": {"type": "many2one", "relation": "hr.employee"},
            "active": {"type": "boolean"},
            "identification_id": {"type": "char"},
            "barcode": {"type": "char"},
            "contract_date_start": {"type": "date"},
        }
        self.records = [
            {
                "id": 101,
                "name": "Ahmed Hassan",
                "work_email": "ahmed.odoo@example.com",
                "department_id": [10, "Engineering"],
                "job_id": [20, "Software Engineer"],
                "parent_id": False,
                "active": True,
                "identification_id": "EMP-A",
                "barcode": False,
                "contract_date_start": "2023-01-15",
            },
            {
                "id": 102,
                "name": "Sara Mohamed",
                "work_email": "sara.odoo@example.com",
                "department_id": [10, "Engineering"],
                "job_id": [21, "AI Engineer"],
                "parent_id": [101, "Ahmed Hassan"],
                "active": True,
                "identification_id": False,
                "barcode": "EMP-B",
                "contract_date_start": "2024-02-01",
            },
        ]

    def test_connection(self):
        return {
            "employee_model_access": "available",
            "employee_count": len(self.records),
            "available_employee_fields": sorted(self.fields),
        }

    def fields_get(self, model):
        return self.fields

    def search_count(self, model, domain):
        return len(self.records)

    def search_read(self, model, domain, fields, offset=0, limit=500):
        return self.records[offset:offset + limit]


def test_employee_fetch_paginates_beyond_former_default_limit(monkeypatch):
    class LargeAdapter:
        name = "Large mock"
        total = 10_001

        def __init__(self):
            self.offsets = []

        def fields_get(self, _model):
            return {"id": {"type": "integer"}, "name": {"type": "char"}}

        def search_count(self, _model, _domain):
            return self.total

        def search_read(
            self,
            _model,
            _domain,
            _fields,
            offset=0,
            limit=500,
        ):
            self.offsets.append(offset)
            return [
                {"id": record_id, "name": f"Employee {record_id}"}
                for record_id in range(offset + 1, min(offset + limit, self.total) + 1)
            ]

    adapter = LargeAdapter()
    monkeypatch.setattr(
        odoo_module,
        "detect_odoo_version",
        lambda config: {"major": 17},
    )
    result = OdooClient(
        OdooConfig(
            "http://localhost:8069",
            "odoo_training_test",
            "integration",
            "test-key",
            30,
        ),
        adapter=adapter,
    ).fetch_employees()

    assert result["total"] == 10_001
    assert len(result["records"]) == 10_001
    assert adapter.offsets == list(range(0, 10_001, 500))


def test_config_requires_safe_environment(monkeypatch):
    monkeypatch.delenv("ODOO_BASE_URL", raising=False)
    monkeypatch.delenv("ODOO_DATABASE", raising=False)
    monkeypatch.delenv("ODOO_USERNAME", raising=False)
    monkeypatch.delenv("ODOO_API_KEY", raising=False)
    with pytest.raises(OdooConfigurationError, match="Missing Odoo"):
        OdooConfig.from_env()


def test_config_accepts_localhost_http(monkeypatch):
    monkeypatch.setenv("ODOO_BASE_URL", "http://localhost:8069")
    monkeypatch.setenv("ODOO_DATABASE", "odoo_training_test")
    monkeypatch.setenv("ODOO_USERNAME", "integration")
    monkeypatch.setenv("ODOO_API_KEY", "test-key")
    monkeypatch.setenv("ODOO_API_TIMEOUT", "30")
    monkeypatch.setenv("ODOO_ALLOWED_HOSTS", "localhost:8069")
    config = OdooConfig.from_env()
    assert config.database == "odoo_training_test"
    assert config.safe_status()["api_key_configured"] is True
    assert set(config.safe_status()) == {
        "configured",
        "base_url",
        "database",
        "api_key_configured",
    }
    assert "test-key" not in repr(config.safe_status())


def test_config_rejects_remote_http(monkeypatch):
    monkeypatch.setenv("ODOO_BASE_URL", "http://odoo.example.test")
    monkeypatch.setenv("ODOO_DATABASE", "odoo")
    monkeypatch.setenv("ODOO_USERNAME", "integration")
    monkeypatch.setenv("ODOO_API_KEY", "test-key")
    monkeypatch.setenv("ODOO_ALLOWED_HOSTS", "odoo.example.test:80")
    with pytest.raises(OdooConfigurationError, match="HTTPS"):
        OdooConfig.from_env()


def test_company_config_requires_exact_allowlisted_origin(monkeypatch):
    monkeypatch.setenv("ODOO_ALLOWED_HOSTS", "odoo.example.test:443")
    config = OdooConfig.from_company_settings(
        base_url="https://odoo.example.test",
        database="company_db",
        username="integration",
        api_key="test-key",
    )
    assert config.base_url == "https://odoo.example.test"

    with pytest.raises(OdooConfigurationError, match="not in ODOO_ALLOWED_HOSTS"):
        OdooConfig.from_company_settings(
            base_url="https://127.0.0.1",
            database="company_db",
            username="integration",
            api_key="test-key",
        )


@pytest.mark.parametrize(
    "base_url",
    [
        "https://user:password@odoo.example.test",
        "https://odoo.example.test/admin",
        "https://odoo.example.test/?next=internal",
        "https://[invalid",
    ],
)
def test_company_config_rejects_ambiguous_or_credential_urls(
    monkeypatch,
    base_url,
):
    monkeypatch.setenv("ODOO_ALLOWED_HOSTS", "odoo.example.test:443")
    with pytest.raises(OdooConfigurationError):
        OdooConfig.from_company_settings(
            base_url=base_url,
            database="company_db",
            username="integration",
            api_key="test-key",
        )


def test_api_key_encryption_requires_persistent_key_and_round_trips(monkeypatch):
    monkeypatch.delenv("ODOO_CREDENTIAL_ENCRYPTION_KEY", raising=False)
    with pytest.raises(OdooConfigurationError, match="must be configured"):
        encrypt_odoo_api_key("test-secret")

    monkeypatch.setenv(
        "ODOO_CREDENTIAL_ENCRYPTION_KEY",
        Fernet.generate_key().decode("ascii"),
    )
    ciphertext = encrypt_odoo_api_key("test-secret")
    assert ciphertext != "test-secret"
    assert decrypt_odoo_api_key(ciphertext) == "test-secret"


def test_legacy_rpc_authentication_and_request_shape(monkeypatch):
    config = OdooConfig(
        "http://localhost:8069",
        "odoo_training_test",
        "integration",
        "legacy-key",
        30,
    )
    adapter = OdooLegacyRpcAdapter(config)

    class Common:
        def authenticate(self, database, username, api_key, context):
            assert (database, username, api_key) == (
                "odoo_training_test",
                "integration",
                "legacy-key",
            )
            return 7

    class Object:
        def execute_kw(
            self,
            database,
            uid,
            api_key,
            model,
            method,
            args,
            kwargs,
        ):
            assert database == "odoo_training_test"
            assert uid == 7
            assert api_key == "legacy-key"
            assert model == "hr.employee"
            assert method == "search_read"
            assert args == [[["active", "=", True]]]
            assert kwargs["offset"] == 20
            assert kwargs["limit"] == 50
            return [{"id": 101, "name": "Ahmed Hassan"}]

    monkeypatch.setattr(
        adapter,
        "_server",
        lambda endpoint: Common() if endpoint == "common" else Object(),
    )
    records = adapter.search_read(
        "hr.employee",
        [["active", "=", True]],
        ["id", "name"],
        offset=20,
        limit=50,
    )
    assert records == [{"id": 101, "name": "Ahmed Hassan"}]


def test_legacy_rpc_transports_use_configured_timeouts():
    http_connection = odoo_module._TimeoutTransport(7).make_connection(
        "localhost:8069"
    )
    https_connection = odoo_module._TimeoutSafeTransport(9).make_connection(
        "odoo.example.test:443"
    )
    assert http_connection.timeout == 7
    assert https_connection.timeout == 9


def test_xmlrpc_uses_common_and_object_endpoints(monkeypatch):
    config = OdooConfig(
        "https://odoo.example.test", "odoo", "integration", "key", 30,
    )
    endpoints = []

    def fake_server_proxy(url, **kwargs):
        endpoints.append(url)
        assert isinstance(kwargs["transport"], odoo_module._TimeoutSafeTransport)
        return object()

    monkeypatch.setattr(odoo_module.xmlrpc.client, "ServerProxy", fake_server_proxy)
    adapter = OdooLegacyRpcAdapter(config)
    adapter._server("common")
    adapter._server("object")
    assert endpoints == [
        "https://odoo.example.test/xmlrpc/2/common",
        "https://odoo.example.test/xmlrpc/2/object",
    ]


def test_xmlrpc_fields_and_count_request_shapes(monkeypatch):
    config = OdooConfig(
        "https://odoo.example.test", "odoo", "integration", "key", 30,
    )
    calls = []

    class Common:
        def authenticate(self, database, username, api_key, context):
            return 7

    class Object:
        def execute_kw(self, database, uid, api_key, model, method, args, kwargs):
            calls.append((database, uid, api_key, model, method, args, kwargs))
            if method == "fields_get":
                return {"name": {"type": "char"}}
            return 3

    adapter = OdooLegacyRpcAdapter(config)
    monkeypatch.setattr(
        adapter, "_server", lambda endpoint: Common() if endpoint == "common" else Object(),
    )
    assert adapter.fields_get("hr.employee") == {"name": {"type": "char"}}
    domain = [["active", "=", True]]
    assert adapter.search_count("hr.employee", domain) == 3
    assert calls == [
        ("odoo", 7, "key", "hr.employee", "fields_get", [],
         {"attributes": ["string", "help", "type", "relation"]}),
        ("odoo", 7, "key", "hr.employee", "search_count", [domain], {}),
    ]


def test_xmlrpc_failed_authentication(monkeypatch):
    config = OdooConfig(
        "https://odoo.example.test", "odoo", "integration", "key", 30,
    )

    class Common:
        def authenticate(self, *args):
            return False

    adapter = OdooLegacyRpcAdapter(config)
    monkeypatch.setattr(adapter, "_server", lambda endpoint: Common())
    with pytest.raises(OdooAuthenticationError):
        adapter.search_count("hr.employee", [])


@pytest.mark.parametrize("operation", ["fields_get", "search_count", "search_read"])
@pytest.mark.parametrize(
    ("failure", "error_type"),
    [
        (TimeoutError("private details"), OdooUnavailableError),
        (xmlrpc.client.Fault(1, "private details"), OdooPermissionError),
    ],
)
def test_xmlrpc_model_failures_are_safe(monkeypatch, operation, failure, error_type):
    config = OdooConfig(
        "https://odoo.example.test", "odoo", "integration", "key", 30,
    )

    class Object:
        def execute_kw(self, *args):
            raise failure

    adapter = OdooLegacyRpcAdapter(config)
    monkeypatch.setattr(adapter, "_authenticate", lambda: 7)
    monkeypatch.setattr(adapter, "_server", lambda endpoint: Object())
    with pytest.raises(error_type) as exc_info:
        if operation == "fields_get":
            adapter.fields_get("hr.employee")
        elif operation == "search_count":
            adapter.search_count("hr.employee", [])
        else:
            adapter.search_read("hr.employee", [], ["id"])
    assert "private details" not in str(exc_info.value)


def test_version_detection_and_odoo_17_selection(monkeypatch):
    config = OdooConfig(
        "https://odoo.example.test",
        "odoo",
        "integration",
        "key",
        30,
    )

    class Common:
        def version(self):
            return {
                "server_version": "17.0",
                "server_serie": "17.0",
                "server_version_info": [17, 0, 0, "final", 0],
            }

    monkeypatch.setattr(OdooLegacyRpcAdapter, "_server", lambda self, endpoint: Common())
    monkeypatch.setattr(
        OdooLegacyRpcAdapter, "test_connection",
        lambda self: {"employee_model_access": "available"},
    )
    assert odoo_module.detect_odoo_version(config)["major"] == 17
    result = OdooClient(config).test_connection()
    assert result["server_version"] == "17.0"
    assert result["selected_adapter"] == "XML-RPC"


@pytest.mark.parametrize("major", [16, 18, 19, 20])
def test_unsupported_version_is_rejected_before_authentication(monkeypatch, major):
    config = OdooConfig(
        "https://odoo.example.test", "odoo", "integration", "key", 30,
    )
    monkeypatch.setattr(
        odoo_module, "detect_odoo_version",
        lambda unused: {"server_version": f"{major}.0", "major": major},
    )
    with pytest.raises(OdooUnavailableError, match="only Odoo 17"):
        OdooClient(config, adapter=None).select_adapter()


@pytest.mark.parametrize("injected", [True, False])
def test_cached_or_injected_adapter_requires_supported_version(monkeypatch, injected):
    config = OdooConfig(
        "https://odoo.example.test", "odoo", "integration", "key", 30,
    )
    version = {"major": 17}
    monkeypatch.setattr(odoo_module, "detect_odoo_version", lambda config: version)
    monkeypatch.setattr(OdooLegacyRpcAdapter, "test_connection", lambda self: {})
    adapter = MockOdooAdapter() if injected else None
    client = OdooClient(config, adapter=adapter)

    selected = client.select_adapter()
    assert selected is client.adapter
    if injected:
        assert selected is adapter

    version["major"] = 19
    with pytest.raises(OdooUnavailableError, match="only Odoo 17"):
        client.select_adapter()


def test_version_discovery_failure_does_not_expose_server_details(monkeypatch):
    config = OdooConfig(
        "https://odoo.example.test", "odoo", "integration", "key", 30,
    )

    class Common:
        def version(self):
            raise xmlrpc.client.Fault(1, "private details")

    monkeypatch.setattr(OdooLegacyRpcAdapter, "_server", lambda self, endpoint: Common())
    with pytest.raises(OdooUnavailableError) as exc_info:
        odoo_module.detect_odoo_version(config)
    assert "private details" not in str(exc_info.value)


def test_version_discovery_rejects_malformed_response(monkeypatch):
    config = OdooConfig(
        "https://odoo.example.test", "odoo", "integration", "key", 30,
    )

    class Common:
        def version(self):
            return ["invalid"]

    monkeypatch.setattr(OdooLegacyRpcAdapter, "_server", lambda self, endpoint: Common())
    with pytest.raises(OdooUnavailableError, match="invalid response"):
        odoo_module.detect_odoo_version(config)


def test_normalization_maps_relationships_and_preserves_source_reference():
    adapter = MockOdooAdapter()
    columns, rows, mapping = normalize_odoo_employees(
        adapter.records,
        odoo_database="odoo_training_test",
    )
    assert "full_name" in columns
    assert rows[0]["department"] == "Engineering"
    assert rows[0]["job_title"] == "Software Engineer"
    assert rows[1]["manager_name"] == "Ahmed Hassan"
    assert rows[0]["employee_id"] == "EMP-A"
    assert rows[1]["employee_id"] == "EMP-B"
    assert rows[0]["hire_date"] is None
    assert rows[0]["contract_start_date"] == "2023-01-15"
    assert mapping["hire_date"] == "hire_date"
    assert mapping["contract_start_date"] is None
    assert rows[0]["_odoo_source_reference"] == (
        "odoo_training_test:101"
    )
    _, namespaced_rows, _ = normalize_odoo_employees(
        adapter.records,
        odoo_database="odoo_training_test",
        source_namespace="connection-4-revision",
    )
    assert namespaced_rows[0]["_odoo_source_reference"] == (
        "connection-4-revision:101"
    )
    assert mapping["full_name"] == "full_name"


def test_generated_employee_id_is_visible_not_silent():
    columns, rows, mapping = normalize_odoo_employees(
        [{
            "id": 303,
            "name": "No Identifier",
            "work_email": "no-id@example.test",
            "department_id": [10, "Engineering"],
            "job_id": [20, "Engineer"],
            "parent_id": False,
            "active": True,
        }],
        odoo_database="odoo_training_test",
    )
    assert rows[0]["employee_id"] == "ODOO-303"
    assert rows[0]["_odoo_employee_id_generated"] is True
    assert "_odoo_source_reference" in columns


def test_o_auth_empty_optional_fields_do_not_create_fake_values():
    _, rows, _ = normalize_odoo_employees(
        [{
            "id": 304,
            "name": "Optional Employee",
            "work_email": False,
            "department_id": False,
            "job_id": False,
            "parent_id": False,
            "active": False,
        }],
        odoo_database="odoo_training_test",
    )
    assert rows[0]["email"] == ""
    assert rows[0]["department"] is None
    assert rows[0]["job_title"] is None
    assert rows[0]["manager_name"] is None
    assert rows[0]["employment_status"] == "Archived"
    assert rows[0]["employment_type"] is None


def test_normalize_empty_employee_list_has_no_mapping_for_absent_columns():
    columns, rows, mapping = normalize_odoo_employees(
        [],
        odoo_database="odoo_training_test",
    )

    assert rows == []
    assert "odoo_create_date" not in columns
    assert set(mapping).issubset(columns)
