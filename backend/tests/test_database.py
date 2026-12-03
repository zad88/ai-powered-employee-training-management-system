
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from backend.tests._database_isolation import (
   DatabaseConfigurationError,
   require_test_database_url,
)


def test_configured_disposable_test_database_is_reachable():
   try:
       test_database_url = require_test_database_url()
   except DatabaseConfigurationError as error:
       pytest.fail(str(error), pytrace=False)

   expected_database_name = make_url(test_database_url).database
   assert expected_database_name is not None
   engine = create_engine(test_database_url)
   try:
       with engine.connect() as connection:
           database_name = connection.execute(
               text("SELECT current_database()")
           ).scalar_one()
   finally:
       engine.dispose()

   assert database_name == expected_database_name
