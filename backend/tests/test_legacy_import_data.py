from unittest.mock import Mock
from types import SimpleNamespace

from pydantic import EmailStr, TypeAdapter
import pytest
from openpyxl import Workbook

import import_data
from backend.scripts.import_client_data_v2 import EmployeeParserV2
from import_data import ExcelDataImporter


def test_employee_placeholder_emails_are_valid_and_unique():
    validate_email = TypeAdapter(EmailStr)
    first = ExcelDataImporter._placeholder_email("employee (1),\n")
    second = ExcelDataImporter._placeholder_email("employee (2),\n")

    assert validate_email.validate_python(first) == first
    assert validate_email.validate_python(second) == second
    assert first != second


@pytest.mark.parametrize("include_samples", [False, True])
def test_sample_assessments_require_explicit_opt_in(monkeypatch, include_samples):
    monkeypatch.setattr(import_data, "SessionLocal", Mock())
    importer = ExcelDataImporter()
    importer.import_courses = Mock()
    importer.import_skills = Mock()
    importer.import_employees = Mock()
    importer.import_skill_assessments = Mock()

    assert importer.run_import("courses", "skills", "employees", sample_assessments=include_samples)
    assert importer.import_skill_assessments.call_count == int(include_samples)


@pytest.mark.parametrize("skill_count", [1, 2])
def test_sample_assessments_support_small_skill_catalogues(monkeypatch, skill_count):
    session = Mock()
    employee_query = Mock()
    employee_query.filter.return_value.all.return_value = [SimpleNamespace(id=1)]
    skill_query = Mock()
    skill_query.all.return_value = [
        SimpleNamespace(skill_id=index) for index in range(1, skill_count + 1)
    ]
    existing_query = Mock()
    existing_query.filter.return_value.first.return_value = None
    session.query.side_effect = [employee_query, skill_query] + [existing_query] * skill_count
    monkeypatch.setattr(import_data, "SessionLocal", lambda: session)
    importer = ExcelDataImporter()

    importer.import_skill_assessments("unused")

    assert importer.stats["errors"] == 0
    assert importer.stats["assessments"] == skill_count
    assert session.add.call_count == skill_count
    assert all(
        call.args[0].evidence_status == "Pending Review"
        for call in session.add.call_args_list
    )


def test_legacy_employee_parser_rejects_course_catalog(tmp_path):
    workbook = Workbook()
    catalog = workbook.active
    catalog.title = "Catalog"
    catalog.append(["Name", "Provider"])
    catalog.append(["Example Course", "Example Provider"])
    reporting = workbook.create_sheet("Reporting")
    reporting.append(["HR Code", "Name", "Manager"])
    path = tmp_path / "training.xlsx"
    workbook.save(path)

    with pytest.raises(ValueError, match="Employee Imports"):
        EmployeeParserV2(path).parse()


def test_legacy_employee_parser_accepts_explicit_employee_columns(tmp_path):
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["Employee ID", "Name"])
    sheet.append(["EMPLOYEE-1", "Example Person"])
    path = tmp_path / "employees.xlsx"
    workbook.save(path)

    parser = EmployeeParserV2(path)
    with import_data.pd.ExcelFile(path) as xls:
        employees = parser._parse_employees(xls)
    assert len(employees) == 1
    assert employees[0]["employee_id"] == "EMPLOYEE-1"
    assert employees[0]["name"] == "Example Person"


def test_employee_import_keeps_manager_name_without_creating_a_link(monkeypatch):
    session = Mock()
    session.query.return_value.filter.return_value.first.return_value = None
    monkeypatch.setattr(import_data, "SessionLocal", lambda: session)
    monkeypatch.setattr(
        import_data.pd, "read_excel",
        lambda *args, **kwargs: import_data.pd.DataFrame([{
            "Column1": "EMPLOYEE-1", "Column2": "Example Person",
            "Column3": "Example Manager",
        }]),
    )
    importer = ExcelDataImporter()

    importer.import_employees("unused")

    employee = session.add.call_args.args[0]
    assert employee.reported_manager_name == "Example Manager"
    assert employee.manager_internal_id is None
    assert employee.manager_id is None
