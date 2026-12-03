from datetime import date
from io import BytesIO
import json
from pathlib import Path

import backend.app.db.models
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from cryptography.fernet import Fernet
from openpyxl import Workbook
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.api.dependencies import authorize_business_request, get_db
from backend.app.api.employee_imports import router as employee_imports_router
from backend.app.core.security import create_access_token
from backend.app.db.auth_models import User, UserCompanyRole
from backend.app.db.base import Base
from backend.app.db.company import Company
from backend.app.db.employee import Employee
from backend.app.db.import_batch import ImportBatch
from backend.app.db.import_issue_correction import ImportIssueCorrection
from backend.app.db.import_row_issue import ImportRowIssue
from backend.app.services.employee_import_pipeline import (
    build_employee_import_preview,
)
from backend.app.services.file_reader import (
    WorksheetSelectionRequired,
    read_tabular_file,
)
from backend.app.services.odoo_client import OdooConfig
import backend.app.api.employee_imports as employee_imports_module


TABLE_NAMES = (
    "companies",
    "users",
    "revoked_access_tokens",
    "employees",
    "user_company_roles",
    "import_batches",
    "import_row_issues",
    "import_issue_corrections",
    "odoo_connections",
)


def _employee(
    employee_id: int,
    company_id: int,
    employee_code: str,
) -> Employee:
    return Employee(
        id=employee_id,
        company_id=company_id,
        employee_id=employee_code,
        full_name=f"Employee {employee_code}",
        email=f"{employee_code.lower()}@example.test",
        job_title="Engineer",
        department="Engineering",
        employment_status="Active",
        hire_date=date(2020, 1, 1),
        job_level="Individual Contributor",
        employment_type="Full-time",
        is_active=True,
    )


@pytest.fixture
def import_env(monkeypatch, tmp_path):
    monkeypatch.setenv("JWT_SECRET_KEY", "employee-import-test-secret-123456")
    monkeypatch.setenv("ODOO_COMPANY_ID", "1")
    monkeypatch.setenv("ODOO_ALLOWED_HOSTS", "localhost:8069")
    monkeypatch.setattr(
        employee_imports_module,
        "IMPORT_STORAGE_ROOT",
        tmp_path / "imports",
    )

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    tables = [Base.metadata.tables[name] for name in TABLE_NAMES]
    Base.metadata.create_all(engine, tables=tables)
    test_session = sessionmaker(bind=engine, expire_on_commit=False)

    with test_session() as db:
        db.add_all([
            Company(company_id=1, company_name="Company One"),
            Company(company_id=2, company_name="Company Two"),
        ])
        db.add_all([
            _employee(10, 1, "TM"),
            _employee(20, 2, "FOREIGN"),
        ])
        db.add_all([
            User(
                user_id=1,
                full_name="Training Manager",
                email="tm@example.test",
                password_hash="not-used",
                is_active=True,
            ),
            User(
                user_id=2,
                full_name="Employee",
                email="employee@example.test",
                password_hash="not-used",
                is_active=True,
            ),
            User(
                user_id=3,
                full_name="Foreign Training Manager",
                email="foreign-tm@example.test",
                password_hash="not-used",
                is_active=True,
            ),
        ])
        db.add_all([
            UserCompanyRole(
                membership_id=1,
                user_id=1,
                company_id=1,
                employee_id=10,
                role="Training Manager",
                is_active=True,
            ),
            UserCompanyRole(
                membership_id=2,
                user_id=2,
                company_id=1,
                employee_id=None,
                role="Employee",
                is_active=True,
            ),
            UserCompanyRole(
                membership_id=3,
                user_id=3,
                company_id=2,
                employee_id=20,
                role="Training Manager",
                is_active=True,
            ),
            ImportBatch(
                id=40,
                company_id=2,
                created_by_user_id=3,
                source_type="CSV",
                entity_type="employee",
                file_name="foreign.csv",
                status="Completed",
                total_rows=1,
                successful_rows=1,
                failed_rows=0,
            ),
        ])
        db.commit()

    app = FastAPI()
    app.include_router(
        employee_imports_router,
        dependencies=[Depends(authorize_business_request)],
    )

    def override_get_db():
        with test_session() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        yield TestClient(app), test_session
    finally:
        Base.metadata.drop_all(engine, tables=list(reversed(tables)))
        engine.dispose()


def _headers(user_id: int, company_id: int = 1) -> dict[str, str]:
    token = create_access_token(user_id)
    return {
        "Authorization": f"Bearer {token}",
        "X-Company-ID": str(company_id),
    }


def _employee_record(
    employee_id: str,
    *,
    email: str | None = None,
    manager_id: str | None = None,
) -> dict[str, object]:
    return {
        "employee_id": employee_id,
        "full_name": f"Employee {employee_id}",
        "email": email or f"{employee_id.lower()}@example.test",
        "job_title": "Engineer",
        "department": "Engineering",
        "employment_status": "Active",
        "hire_date": "2024-01-15",
        "job_level": "Individual Contributor",
        "employment_type": "Full-time",
        "manager_id": manager_id,
    }


def test_csv_xlsx_xls_and_json_parsers(import_env):
    xlsx_book = Workbook()
    first_sheet = xlsx_book.active
    first_sheet.title = "Employees"
    first_sheet.append(["employee_id", "full_name"])
    first_sheet.append(["XLSX-1", "Excel Employee"])
    second_sheet = xlsx_book.create_sheet("Other")
    second_sheet.append(["employee_id", "full_name"])
    second_sheet.append(["XLSX-2", "Second Sheet"])
    xlsx_bytes = BytesIO()
    xlsx_book.save(xlsx_bytes)

    csv_result = read_tabular_file(
        b"employee_id,full_name\nCSV-1,CSV Employee\n",
        "employees.csv",
    )
    json_result = read_tabular_file(
        json.dumps([{"employee_id": "JSON-1", "full_name": "JSON Employee"}])
        .encode(),
        "employees.json",
    )
    xls_path = (
        Path(__file__).parent / "fixtures" / "employees_legacy.xls"
    )
    xls_result = read_tabular_file(xls_path.read_bytes(), "employees.xls")

    assert csv_result["rows"][0]["employee_id"] == "CSV-1"
    assert json_result["rows"][0]["employee_id"] == "JSON-1"
    assert xls_result["rows"][0]["employee_id"] == "XLS-001"

    with pytest.raises(WorksheetSelectionRequired) as selection:
        read_tabular_file(
            xlsx_bytes.getvalue(),
            "employees.xlsx",
            require_sheet_selection=True,
        )
    assert selection.value.sheet_names == ["Employees", "Other"]

    selected = read_tabular_file(
        xlsx_bytes.getvalue(),
        "employees.xlsx",
        sheet_name="Other",
        require_sheet_selection=True,
    )
    assert selected["worksheet"] == "Other"
    assert selected["rows"][0]["employee_id"] == "XLSX-2"


def test_rejects_duplicate_excel_headers(import_env):
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.append(["employee_id", "employee_id"])
    worksheet.append(["A1", "A2"])
    content = BytesIO()
    workbook.save(content)

    with pytest.raises(ValueError, match="duplicate"):
        read_tabular_file(content.getvalue(), "duplicate-headers.xlsx")


def test_excel_parser_ignores_only_empty_trailing_unheaded_columns(import_env):
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.append(["course_title", "duration"])
    worksheet.append(["Embedded C", 16])
    worksheet["D1"] = ""
    empty_content = BytesIO()
    workbook.save(empty_content)

    parsed = read_tabular_file(empty_content.getvalue(), "catalogue.xlsx")
    assert parsed["columns"] == ["course_title", "duration"]
    assert parsed["rows"] == [{"course_title": "Embedded C", "duration": 16}]

    worksheet["D2"] = "unmapped value"
    populated_content = BytesIO()
    workbook.save(populated_content)
    with pytest.raises(ValueError, match="columns without a header"):
        read_tabular_file(populated_content.getvalue(), "catalogue.xlsx")


@pytest.mark.parametrize(
    ("content", "filename"),
    [
        (b"not,csv\n\"unterminated", "bad.csv"),
        (b"PK\x03\x04invalid", "bad.xlsx"),
        (b"{}", "bad.json"),
        (b"[{\"employee_id\":{\"nested\":true}}]", "bad.json"),
        (b"<employees/>", "bad.xml"),
    ],
)
def test_rejects_malformed_and_unsupported_files(import_env, content, filename):
    with pytest.raises(ValueError):
        read_tabular_file(content, filename)


def test_preview_reports_missing_duplicate_and_invalid_manager_records(import_env):
    _, test_session = import_env
    columns = [
        "employee_id",
        "full_name",
        "email",
        "job_title",
        "department",
        "employment_status",
        "hire_date",
        "job_level",
        "employment_type",
        "manager_id",
    ]
    mapping = {column: column for column in columns}

    with test_session() as db:
        rows = [
            _employee_record("DUPLICATE"),
            _employee_record("DUPLICATE", email="second@example.test"),
            _employee_record("Case-ID"),
            _employee_record("case-id", email="case-id-2@example.test"),
            _employee_record("CROSS-COMPANY", manager_id="FOREIGN"),
            _employee_record("UNKNOWN-MANAGER", manager_id="UNKNOWN"),
            _employee_record("TM"),
        ]
        preview = build_employee_import_preview(
            db, 1, columns, rows, mapping
        )
        errors = preview["errors"]
        duplicate_rows = {
            error["row_number"]
            for error in errors
            if error["type"] == "duplicate_in_file"
        }

        assert duplicate_rows == {2, 3, 4, 5}
        assert any(
            error["type"] == "invalid_manager_reference"
            and error["raw_value"] == "FOREIGN"
            for error in errors
        )
        assert any(
            error["type"] == "invalid_manager_reference"
            and error["raw_value"] == "UNKNOWN"
            for error in errors
        )
        assert any(
            error["type"] == "duplicate_in_database"
            and error["field"] == "employee_id"
            for error in errors
        )
        assert preview["summary"]["invalid_rows"] == 7

        missing_mapping = dict(mapping)
        missing_mapping.pop("department")
        incomplete = build_employee_import_preview(
            db, 1, columns, [_employee_record("MISSING-MAP")],
            missing_mapping,
        )
        assert "department" in incomplete["missing_mappings"]
        assert incomplete["summary"]["ready_for_confirmation"] is False

        reporting_cycle = build_employee_import_preview(
            db,
            1,
            columns,
            [
                _employee_record("CYCLE-A", manager_id="CYCLE-B"),
                _employee_record("CYCLE-B", manager_id="CYCLE-A"),
                _employee_record("SELF", manager_id="SELF"),
            ],
            mapping,
        )
        assert any(
            error["type"] == "manager_cycle"
            for error in reporting_cycle["errors"]
        )
        assert any(
            error["type"] == "invalid_manager_reference"
            and error["raw_value"] == "SELF"
            for error in reporting_cycle["errors"]
        )


def test_preview_requires_text_identifiers_and_preserves_leading_zeros(import_env):
    _, test_session = import_env
    columns = [
        "employee_id",
        "full_name",
        "email",
        "job_title",
        "department",
        "employment_status",
        "hire_date",
        "job_level",
        "employment_type",
        "manager_id",
    ]
    mapping = {column: column for column in columns}

    numeric_record = _employee_record("placeholder")
    numeric_record["employee_id"] = 123
    leading_zero_record = _employee_record("000123")

    with test_session() as db:
        preview = build_employee_import_preview(
            db,
            1,
            columns,
            [numeric_record, leading_zero_record],
            mapping,
        )

    numeric_id_error = next(
        error
        for error in preview["errors"]
        if error["field"] == "employee_id"
        and error["row_number"] == 2
    )
    assert numeric_id_error["type"] == "invalid_value"
    assert numeric_id_error["raw_value"] == 123
    assert preview["rows"][0]["data"]["employee_id"] == 123
    assert preview["rows"][0]["importable"] is False
    assert preview["rows"][1]["data"]["employee_id"] == "000123"
    assert preview["rows"][1]["importable"] is True


def test_preview_rejects_numeric_manager_id_and_preserves_raw_value(import_env):
    _, test_session = import_env
    numeric_manager_record = _employee_record("EMPLOYEE-1")
    numeric_manager_record["manager_id"] = 123
    columns = list(numeric_manager_record)
    mapping = {column: column for column in columns}

    with test_session() as db:
        preview = build_employee_import_preview(
            db,
            1,
            columns,
            [numeric_manager_record],
            mapping,
        )

    manager_id_error = next(
        error
        for error in preview["errors"]
        if error["field"] == "manager_id"
        and error["row_number"] == 2
    )
    assert manager_id_error["type"] == "invalid_value"
    assert manager_id_error["raw_value"] == 123
    assert preview["rows"][0]["data"]["manager_id"] == 123
    assert preview["rows"][0]["importable"] is False


def test_excel_numeric_identifier_format_is_not_reconstructed(import_env):
    _, test_session = import_env
    numeric_record = _employee_record("placeholder")
    numeric_record["employee_id"] = 123
    columns = list(numeric_record)

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.append(columns)
    worksheet.append([numeric_record[column] for column in columns])
    worksheet["A2"].number_format = "000000"
    contents = BytesIO()
    workbook.save(contents)

    parsed = read_tabular_file(contents.getvalue(), "employee-ids.xlsx")
    assert parsed["rows"][0]["employee_id"] == 123

    mapping = {column: column for column in parsed["columns"]}
    with test_session() as db:
        preview = build_employee_import_preview(
            db,
            1,
            parsed["columns"],
            parsed["rows"],
            mapping,
        )

    numeric_id_error = next(
        error
        for error in preview["errors"]
        if error["field"] == "employee_id"
        and error["row_number"] == 2
    )
    assert numeric_id_error["raw_value"] == 123
    assert preview["rows"][0]["data"]["employee_id"] == 123
    assert preview["rows"][0]["importable"] is False


def test_odoo_empty_fetch_preview_returns_empty_batch(import_env, monkeypatch):
    client, test_session = import_env
    config = OdooConfig(
        "http://localhost:8069",
        "odoo_training_test",
        "integration",
        "test-key",
        30,
    )

    class FakeOdooClient:
        def __init__(self, _config):
            pass

        def fetch_employees(self, **_kwargs):
            return {"records": [], "total": 0}

    monkeypatch.setattr(
        employee_imports_module.OdooConfig,
        "from_env",
        classmethod(lambda _cls: config),
    )
    monkeypatch.setattr(
        employee_imports_module,
        "OdooClient",
        FakeOdooClient,
    )
    monkeypatch.setattr(
        employee_imports_module,
        "detect_odoo_version",
        lambda _config: {"server_version": "17.0"},
    )

    response = client.post(
        "/employee-imports/odoo/fetch-preview",
        headers=_headers(1),
        json={"column_mapping": None},
    )

    assert response.status_code == 200, response.text
    preview = response.json()
    assert preview["total_fetched"] == 0
    assert preview["rows"] == []
    assert preview["summary"]["total_rows"] == 0
    with test_session() as db:
        assert db.query(Employee).filter(Employee.company_id == 1).count() == 1


def test_odoo_fetch_preview_uses_pipeline_and_confirmation(import_env, monkeypatch):
    client, test_session = import_env
    config = OdooConfig(
        "http://localhost:8069",
        "odoo_training_test",
        "integration",
        "test-key",
        30,
    )

    odoo_records = [
        {
            "id": 101,
            "name": "Ahmed Hassan",
            "work_email": "ahmed.odoo@example.com",
            "department_id": [10, "Engineering"],
            "job_id": [20, "Software Engineer"],
            "parent_id": False,
            "active": True,
            "identification_id": "ODOO-EMP-101",
            "contract_date_start": "2023-01-15",
            "contract_type_id": [30, "Full-time"],
            "create_date": "2023-01-15 00:00:00",
            "write_date": "2023-01-15 00:00:00",
        },
    ]

    class FakeOdooClient:
        def __init__(self, _config):
            pass

        def fetch_employees(self, **_kwargs):
            return {
                "records": list(odoo_records),
                "total": len(odoo_records),
            }

    monkeypatch.setattr(
        employee_imports_module.OdooConfig,
        "from_env",
        classmethod(lambda _cls: config),
    )
    monkeypatch.setattr(
        employee_imports_module,
        "OdooClient",
        FakeOdooClient,
    )
    monkeypatch.setattr(
        employee_imports_module,
        "detect_odoo_version",
        lambda _config: {"server_version": "17.0"},
    )

    headers = _headers(1)
    fetched = client.post(
        "/employee-imports/odoo/fetch-preview",
        headers=headers,
        json={},
    )
    assert fetched.status_code == 200, fetched.text
    preview = fetched.json()
    assert preview["source_type"] == "ODOO"
    assert preview["total_fetched"] == 1
    assert "contract_start_date" in preview["columns"]
    assert preview["summary"]["ready_for_confirmation"] is True

    column_mapping = dict(preview["column_mapping"])
    column_mapping["hire_date"] = None
    column_mapping["contract_start_date"] = "hire_date"
    validated = client.post(
        f"/employee-imports/{preview['batch_id']}/preview",
        headers=headers,
        json={"column_mapping": column_mapping},
    )
    assert validated.status_code == 200
    validated_preview = validated.json()
    assert validated_preview["rows"][0]["data"]["full_name"] == "Ahmed Hassan"
    assert validated_preview["rows"][0]["data"]["department"] == "Engineering"
    assert validated_preview["rows"][0]["data"]["job_title"] == "Software Engineer"
    assert validated_preview["rows"][0]["data"]["hire_date"] == "2023-01-15"
    assert validated_preview["summary"]["importable_rows"] == 1
    assert validated_preview["summary"]["ready_for_confirmation"] is True

    declined = client.post(
        f"/employee-imports/{validated_preview['batch_id']}/confirm",
        headers=headers,
        json={"confirmed": False},
    )
    assert declined.status_code == 400

    confirmed = client.post(
        f"/employee-imports/{validated_preview['batch_id']}/confirm",
        headers=headers,
        json={"confirmed": True},
    )
    assert confirmed.status_code == 200
    with test_session() as db:
        imported = db.query(Employee).filter(
            Employee.company_id == 1,
            Employee.employee_id == "ODOO-EMP-101",
        ).one()
        assert imported.full_name == "Ahmed Hassan"
        assert imported.hire_date == date(2023, 1, 15)

    column_mapping["contract_start_date"] = "hire_date"
    repeated = client.post(
        "/employee-imports/odoo/fetch-preview",
        headers=headers,
        json={"column_mapping": column_mapping},
    )
    assert repeated.status_code == 200, repeated.text
    assert repeated.json()["rows"][0]["source_status"] == "previously_imported"
    assert repeated.json()["summary"]["importable_rows"] == 0
    closed = client.post(
        f"/employee-imports/{repeated.json()['batch_id']}/confirm",
        headers=headers,
        json={"confirmed": True},
    )
    assert closed.status_code == 200, closed.text
    assert closed.json()["summary"]["successful_rows"] == 0

    odoo_records[0]["name"] = "Ahmed Hassan Updated"
    odoo_records[0]["write_date"] = "2024-04-01 10:00:00"
    changed = client.post(
        "/employee-imports/odoo/fetch-preview",
        headers=headers,
        json={"column_mapping": column_mapping},
    )
    assert changed.status_code == 200, changed.text
    changed_preview = changed.json()
    assert changed_preview["rows"][0]["source_status"] == "changed"
    assert changed_preview["rows"][0]["importable"] is False

    saved = client.patch(
        f"/employee-imports/{changed_preview['batch_id']}/rows",
        headers=headers,
        json={
            "rows": [{
                "row_number": 2,
                "values": {"full_name": "Ahmed Hassan Reviewed"},
                "source_decision": "update",
            }],
        },
    )
    assert saved.status_code == 200, saved.text
    reviewed = client.post(
        f"/employee-imports/{changed_preview['batch_id']}/preview",
        headers=headers,
        json={"column_mapping": column_mapping},
    )
    assert reviewed.status_code == 200, reviewed.text
    reviewed_row = reviewed.json()["rows"][0]
    assert reviewed_row["data"]["full_name"] == "Ahmed Hassan Reviewed"
    assert reviewed_row["manually_edited_fields"] == ["full_name"]
    assert reviewed_row["importable"] is True

    odoo_records[0]["name"] = "A newer Odoo value"
    odoo_records[0]["write_date"] = "2024-04-02 10:00:00"
    stale_confirmation = client.post(
        f"/employee-imports/{changed_preview['batch_id']}/confirm",
        headers=headers,
        json={"confirmed": True},
    )
    assert stale_confirmation.status_code == 409
    assert "changed after preview" in stale_confirmation.json()["detail"]

    odoo_records[0]["name"] = "Ahmed Hassan Updated"
    odoo_records[0]["write_date"] = "2024-04-01 10:00:00"
    updated = client.post(
        f"/employee-imports/{changed_preview['batch_id']}/confirm",
        headers=headers,
        json={"confirmed": True},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["summary"]["updated_rows"] == 1
    with test_session() as db:
        imported = db.query(Employee).filter(
            Employee.company_id == 1,
            Employee.employee_id == "ODOO-EMP-101",
        ).one()
        assert imported.full_name == "Ahmed Hassan Reviewed"
    assert odoo_records[0]["name"] == "Ahmed Hassan Updated"

    odoo_records[0]["name"] = "Source change to leave unchanged"
    odoo_records[0]["write_date"] = "2024-04-03 10:00:00"
    keep_batch = client.post(
        "/employee-imports/odoo/fetch-preview",
        headers=headers,
        json={"column_mapping": column_mapping},
    ).json()
    assert keep_batch["rows"][0]["source_status"] == "changed"
    kept = client.patch(
        f"/employee-imports/{keep_batch['batch_id']}/rows",
        headers=headers,
        json={
            "rows": [{
                "row_number": 2,
                "source_decision": "keep",
            }],
        },
    )
    assert kept.status_code == 200, kept.text
    keep_preview = client.post(
        f"/employee-imports/{keep_batch['batch_id']}/preview",
        headers=headers,
        json={"column_mapping": column_mapping},
    )
    assert keep_preview.status_code == 200, keep_preview.text
    assert keep_preview.json()["summary"]["skipped_rows"] == 1
    keep_confirmation = client.post(
        f"/employee-imports/{keep_batch['batch_id']}/confirm",
        headers=headers,
        json={"confirmed": True},
    )
    assert keep_confirmation.status_code == 200, keep_confirmation.text
    with test_session() as db:
        imported = db.query(Employee).filter(
            Employee.company_id == 1,
            Employee.employee_id == "ODOO-EMP-101",
        ).one()
        assert imported.full_name == "Ahmed Hassan Reviewed"

    acknowledged = client.post(
        "/employee-imports/odoo/fetch-preview",
        headers=headers,
        json={"column_mapping": column_mapping},
    )
    assert acknowledged.status_code == 200, acknowledged.text
    assert acknowledged.json()["rows"][0]["source_status"] == "previously_imported"


def test_odoo_connection_is_encrypted_and_company_scoped(
    import_env,
    monkeypatch,
):
    client, test_session = import_env
    encryption_key = Fernet.generate_key().decode("ascii")
    monkeypatch.setenv("ODOO_CREDENTIAL_ENCRYPTION_KEY", encryption_key)

    with test_session() as db:
        legacy_batch = ImportBatch(
            company_id=1,
            created_by_user_id=1,
            source_type="ODOO",
            entity_type="employee",
            file_name="legacy-odoo.json",
            status="Completed",
            total_rows=1,
            successful_rows=1,
            failed_rows=0,
        )
        db.add(legacy_batch)
        db.commit()
        db.refresh(legacy_batch)
        employee_imports_module.save_batch_files(
            company_id=1,
            batch_id=legacy_batch.id,
            filename=legacy_batch.file_name,
            file_content=b"[]",
            metadata={
                "odoo_base_url": "http://localhost:8069",
                "odoo_database": "company_one",
                "odoo_source_references": ["company_one:100"],
            },
        )

    saved = client.put(
        "/employee-imports/odoo/connection",
        headers=_headers(1),
        json={
            "base_url": "http://localhost:8069",
            "database": "company_one",
            "username": "integration",
            "api_key": "company-one-secret",
        },
    )
    assert saved.status_code == 200, saved.text
    saved_status = saved.json()
    assert saved_status["configured"] is True
    assert saved_status["database"] == "company_one"
    assert saved_status["api_key_configured"] is True
    assert saved_status.get("api_key") is None
    assert saved_status.get("api_key_encrypted") is None

    with test_session() as db:
        connection = db.query(
            employee_imports_module.OdooConnection
        ).filter_by(company_id=1).one()
        encrypted_key = connection.api_key_encrypted
        first_version = connection.config_version
        first_source_namespace = connection.source_namespace
        assert encrypted_key != "company-one-secret"
        assert first_source_namespace == "legacy"

    updated = client.put(
        "/employee-imports/odoo/connection",
        headers=_headers(1),
        json={
            "base_url": "http://localhost:8069",
            "database": "company_one",
            "username": "integration",
            "api_key": "",
        },
    )
    assert updated.status_code == 200, updated.text
    with test_session() as db:
        connection = db.query(
            employee_imports_module.OdooConnection
        ).filter_by(company_id=1).one()
        assert connection.api_key_encrypted == encrypted_key
        assert connection.config_version != first_version
        assert connection.source_namespace == first_source_namespace

    monkeypatch.setenv(
        "ODOO_ALLOWED_HOSTS",
        "localhost:8069,127.0.0.1:8069",
    )
    changed_source = client.put(
        "/employee-imports/odoo/connection",
        headers=_headers(1),
        json={
            "base_url": "http://127.0.0.1:8069",
            "database": "company_one",
            "username": "integration",
            "api_key": "",
        },
    )
    assert changed_source.status_code == 200, changed_source.text
    with test_session() as db:
        connection = db.query(
            employee_imports_module.OdooConnection
        ).filter_by(company_id=1).one()
        assert connection.source_namespace != first_source_namespace

    foreign_status = client.get(
        "/employee-imports/odoo/status",
        headers=_headers(3, company_id=2),
    )
    assert foreign_status.status_code == 200
    assert foreign_status.json()["configured"] is False
    assert foreign_status.json().get("database") is None


def test_odoo_updates_only_mapped_nonempty_fields():
    updates = employee_imports_module._odoo_update_values(
        {
            "employee_id": "NEW-EXTERNAL-ID",
            "full_name": "Updated Name",
            "email": "",
            "department": None,
            "manager_id": None,
            "employment_status": "Archived",
        },
        {
            "employee_id": "employee_id",
            "full_name": "full_name",
            "email": "email",
            "department": "department",
            "manager_name": "manager_name",
            "employment_status": "employment_status",
        },
    )
    assert updates == {
        "full_name": "Updated Name",
        "employment_status": "Archived",
        "is_active": False,
    }


def test_training_manager_preview_requires_confirmation_before_writes(import_env):
    client, test_session = import_env
    csv_content = (
        "employee_id,full_name,email,job_title,department,"
        "employment_status,hire_date,employment_type,manager_id,company_id\n"
        "NEW-MGR,New Manager,new-manager@example.test,Manager,Engineering,"
        "Active,2024-01-15,Full-time,TM,2\n"
        "NEW-EMP,New Employee,new-employee@example.test,Engineer,Engineering,"
        "Active,2024-01-15,Full-time,NEW-MGR,2\n"
    ).encode()
    headers = _headers(1)

    with test_session() as db:
        starting_company_one = db.query(Employee).filter(
            Employee.company_id == 1
        ).count()
        starting_company_two = db.query(Employee).filter(
            Employee.company_id == 2
        ).count()

    upload = client.post(
        "/employee-imports/upload",
        headers=headers,
        files={"file": ("employees.csv", csv_content, "text/csv")},
    )
    assert upload.status_code == 200
    batch_id = upload.json()["batch_id"]

    preview = client.post(
        f"/employee-imports/{batch_id}/preview",
        headers=headers,
        json={},
    )
    assert preview.status_code == 200
    assert preview.json()["summary"]["importable_rows"] == 2
    assert preview.json()["column_mapping"]["company_id"] is None

    with test_session() as db:
        assert db.query(Employee).filter(
            Employee.company_id == 1
        ).count() == starting_company_one
        assert db.query(Employee).filter(
            Employee.company_id == 2
        ).count() == starting_company_two

    declined = client.post(
        f"/employee-imports/{batch_id}/confirm",
        headers=headers,
        json={"confirmed": False},
    )
    assert declined.status_code == 400

    confirmed = client.post(
        f"/employee-imports/{batch_id}/confirm",
        headers=headers,
        json={"confirmed": True},
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["summary"]["successful_rows"] == 2

    with test_session() as db:
        imported = db.query(Employee).filter(
            Employee.company_id == 1,
            Employee.employee_id.in_(["NEW-MGR", "NEW-EMP"]),
        ).all()
        assert len(imported) == 2
        imported_by_code = {
            employee.employee_id: employee for employee in imported
        }
        assert imported_by_code["NEW-MGR"].manager_internal_id == 10
        assert (
            imported_by_code["NEW-EMP"].manager_internal_id
            == imported_by_code["NEW-MGR"].id
        )
        warning_issues = db.query(ImportRowIssue).filter(
            ImportRowIssue.batch_id == batch_id
        ).all()
        assert len(warning_issues) == 2
        assert all(issue.status == "Resolved" for issue in warning_issues)
        assert db.query(Employee).filter(
            Employee.company_id == 2
        ).count() == starting_company_two


def test_preview_records_row_errors_without_importing_employees(import_env):
    client, test_session = import_env
    csv_content = (
        "employee_id,full_name,email,job_title,department,"
        "employment_status,hire_date,employment_type\n"
        "TM,Duplicate Employee,duplicate@example.test,Engineer,Engineering,"
        "Active,2024-01-15,Full-time\n"
    ).encode()
    headers = _headers(1)

    with test_session() as db:
        starting_count = db.query(Employee).filter(
            Employee.company_id == 1
        ).count()

    upload = client.post(
        "/employee-imports/upload",
        headers=headers,
        files={"file": ("duplicate.csv", csv_content, "text/csv")},
    )
    assert upload.status_code == 200
    batch_id = upload.json()["batch_id"]
    preview = client.post(
        f"/employee-imports/{batch_id}/preview",
        headers=headers,
        json={},
    )
    assert preview.status_code == 200
    assert preview.json()["summary"]["invalid_rows"] == 1

    with test_session() as db:
        assert db.query(Employee).filter(
            Employee.company_id == 1
        ).count() == starting_count
        issues = db.query(ImportRowIssue).filter(
            ImportRowIssue.batch_id == batch_id
        ).all()
        assert any(
            issue.issue_type == "duplicate_in_database"
            and issue.status == "Open"
            for issue in issues
        )
        assert any(
            issue.issue_type.startswith("warning_")
            and issue.status == "Resolved"
            for issue in issues
        )

    issues_response = client.get(
        f"/employee-imports/{batch_id}/issues?company_id=1&status=Open",
        headers=headers,
    )
    assert issues_response.status_code == 200
    assert issues_response.json()["total_issues"] == 1


def test_reprocessing_requires_confirmation_and_preserves_validation(import_env):
    client, test_session = import_env
    headers = _headers(1)
    csv_content = (
        "employee_id,full_name,email,job_title,department,"
        "employment_status,hire_date,employment_type,manager_id\n"
        "0001,Manager,manager@example.test,Manager,Engineering,"
        "Active,2024-01-15,Full-time,TM\n"
        "0002,Employee,bad-email,Engineer,Engineering,"
        "Active,2024-01-15,Full-time,0001\n"
    ).encode()
    upload = client.post(
        "/employee-imports/upload",
        headers=headers,
        files={"file": ("employees.csv", csv_content, "text/csv")},
    )
    batch_id = upload.json()["batch_id"]
    assert client.post(
        f"/employee-imports/{batch_id}/preview", headers=headers, json={}
    ).status_code == 200
    initial = client.post(
        f"/employee-imports/{batch_id}/confirm",
        headers=headers,
        json={"confirmed": True},
    )
    assert initial.status_code == 200
    assert initial.json()["summary"]["successful_rows"] == 1
    issues = client.get(
        f"/employee-imports/{batch_id}/issues?company_id=1&status=Open",
        headers=headers,
    ).json()["issues"]
    issue = next(item for item in issues if item["field_name"] == "email")
    saved = client.patch(
        f"/employee-imports/{batch_id}/issues/{issue['id']}?company_id=1",
        headers=headers,
        json={"corrected_value": "employee@example.test"},
    )
    assert saved.status_code == 200

    unconfirmed = client.post(
        f"/employee-imports/{batch_id}/reprocess?company_id=1",
        headers=headers,
    )
    assert unconfirmed.status_code == 400
    with test_session() as db:
        assert db.query(Employee).filter_by(company_id=1, employee_id="0002").first() is None

    confirmed = client.post(
        f"/employee-imports/{batch_id}/reprocess?company_id=1",
        headers=headers,
        json={"confirmed": True},
    )
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["summary"]["newly_imported_rows"] == 1
    with test_session() as db:
        manager = db.query(Employee).filter_by(company_id=1, employee_id="0001").one()
        employee = db.query(Employee).filter_by(company_id=1, employee_id="0002").one()
        assert employee.manager_internal_id == manager.id
        assert employee.email == "employee@example.test"
        audit = db.query(ImportIssueCorrection).filter_by(issue_id=issue["id"]).one()
        assert audit.status == "Applied"
        assert audit.original_value == "bad-email"
        assert audit.applied_value == "employee@example.test"

    repeated = client.post(
        f"/employee-imports/{batch_id}/reprocess?company_id=1",
        headers=headers,
        json={"confirmed": True},
    )
    assert repeated.status_code == 200
    assert repeated.json()["newly_imported_rows"] == 0


def test_reprocessing_rejects_odoo_legacy_bypass(import_env):
    client, test_session = import_env
    with test_session() as db:
        batch = ImportBatch(
            company_id=1,
            created_by_user_id=1,
            source_type="ODOO",
            entity_type="employee",
            file_name="odoo.json",
            status="Completed with errors",
            total_rows=1,
            successful_rows=0,
            failed_rows=1,
        )
        db.add(batch)
        db.flush()
        batch_id = batch.id
        db.add(ImportRowIssue(
            batch_id=batch_id,
            row_number=2,
            field_name="email",
            issue_type="invalid_email",
            message="Invalid email.",
            status="Open",
        ))
        db.commit()
    response = client.post(
        f"/employee-imports/{batch_id}/reprocess?company_id=1",
        headers=_headers(1),
        json={"confirmed": True},
    )
    assert response.status_code == 409
    assert "Odoo batches" in response.json()["detail"]


def test_reprocessing_revalidates_manager_before_import(import_env):
    client, test_session = import_env
    headers = _headers(1)
    csv_content = (
        "employee_id,full_name,email,job_title,department,"
        "employment_status,hire_date,employment_type,manager_id\n"
        "0003,Employee,bad-email,Engineer,Engineering,"
        "Active,2024-01-15,Full-time,TM\n"
    ).encode()
    upload = client.post(
        "/employee-imports/upload",
        headers=headers,
        files={"file": ("employees.csv", csv_content, "text/csv")},
    )
    batch_id = upload.json()["batch_id"]
    assert client.post(
        f"/employee-imports/{batch_id}/preview", headers=headers, json={}
    ).status_code == 200
    assert client.post(
        f"/employee-imports/{batch_id}/confirm",
        headers=headers,
        json={"confirmed": True},
    ).status_code == 200
    issues = client.get(
        f"/employee-imports/{batch_id}/issues?company_id=1&status=Open",
        headers=headers,
    ).json()["issues"]
    issue = next(item for item in issues if item["field_name"] == "email")
    assert client.patch(
        f"/employee-imports/{batch_id}/issues/{issue['id']}?company_id=1",
        headers=headers,
        json={"corrected_value": "employee3@example.test"},
    ).status_code == 200
    with test_session() as db:
        db.query(Employee).filter_by(company_id=1, employee_id="TM").one().is_active = False
        db.commit()

    response = client.post(
        f"/employee-imports/{batch_id}/reprocess?company_id=1",
        headers=headers,
        json={"confirmed": True},
    )
    assert response.status_code == 200, response.text
    assert response.json()["summary"]["newly_imported_rows"] == 0
    with test_session() as db:
        assert db.query(Employee).filter_by(company_id=1, employee_id="0003").first() is None
        assert db.query(ImportRowIssue).filter_by(
            batch_id=batch_id, field_name="manager_id", status="Open"
        ).count() == 1
        assert db.query(ImportIssueCorrection).filter_by(issue_id=issue["id"]).one().status == "Approved"


def test_import_authorization_and_company_isolation(import_env):
    client, _ = import_env

    unauthenticated = client.get("/employee-imports/history")
    assert unauthenticated.status_code == 401

    employee_upload = client.post(
        "/employee-imports/upload",
        headers=_headers(2),
        files={
            "file": (
                "employees.json",
                b'[{"employee_id":"E1"}]',
                "application/json",
            )
        },
    )
    assert employee_upload.status_code == 403

    company_tamper = client.get(
        "/employee-imports/history?company_id=2",
        headers=_headers(1),
    )
    assert company_tamper.status_code in {400, 403}

    foreign_batch = client.post(
        "/employee-imports/40/preview?company_id=1",
        headers=_headers(1),
        json={},
    )
    assert foreign_batch.status_code == 404

    company_one_history = client.get(
        "/employee-imports/history",
        headers=_headers(1),
    )
    assert company_one_history.status_code == 200
    assert 40 not in {
        batch["batch_id"]
        for batch in company_one_history.json()["batches"]
    }
