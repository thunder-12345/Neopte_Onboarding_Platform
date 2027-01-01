"""The documented setup is `flask db upgrade`, so it has to build every table."""
import os
import subprocess
import sys

from sqlalchemy import create_engine, inspect

from project import db
from tests.conftest import ROOT


def test_migrations_build_the_full_schema(tmp_path):
    url = f"sqlite:///{tmp_path}/fresh.db"
    subprocess.run([sys.executable, "-m", "flask", "--app", "app", "db", "upgrade"],
                   cwd=ROOT, env={**os.environ, "DATABASE_URL": url}, check=True, capture_output=True)
    database = inspect(create_engine(url))
    for table in db.metadata.sorted_tables:
        columns = {column["name"] for column in database.get_columns(table.name)}
        assert columns == {column.name for column in table.columns}, table.name
