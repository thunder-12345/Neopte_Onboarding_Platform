"""Shared fixtures. Tests use a temporary SQLite file and a fake R2 client, so
they never touch a real database, the network, or Cloudflare."""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# project/__init__.py reads these at import time, and load_dotenv() does not
# override variables that are already set, so a developer's .env can't leak in.
_db_dir = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = f"sqlite:///{_db_dir.name}/test.db"
os.environ["SECRET_KEY"] = "test-only"
os.environ["R2_ACCOUNT_ID"] = "test"
os.environ["R2_ACCESS_KEY_ID"] = "test"
os.environ["R2_SECRET_ACCESS_KEY"] = "test"

import pytest

import app as app_module
from project import app as flask_app, db
from project.models import User

PASSWORD = "correct-horse"


class FakeR2:
    def __init__(self):
        self.objects = {}

    def upload_fileobj(self, fileobj, bucket, key):
        self.objects[key] = fileobj.read()

    def generate_presigned_url(self, operation, Params, ExpiresIn):
        return f"https://r2.test/{Params['Key']}"


@pytest.fixture
def app():
    flask_app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
    with flask_app.app_context():
        db.drop_all()
        db.create_all()
        yield flask_app
        db.session.remove()


@pytest.fixture
def r2(monkeypatch):
    fake = FakeR2()
    monkeypatch.setattr(app_module, "r2", fake)
    return fake


@pytest.fixture
def make_user(app):
    def make(role, name=None):
        name = name or role.title()
        user = User(name=name, email=f"{name.lower().replace(' ', '.')}@example.com", password=PASSWORD)
        user.role = role
        db.session.add(user)
        db.session.commit()
        return user

    return make


@pytest.fixture
def login(app):
    """Returns a separate logged-in client per user."""

    def do_login(user):
        client = app.test_client()
        response = client.post("/login", data={"email": user.email, "password": PASSWORD})
        assert response.status_code == 302
        # The fixture's app context outlives each request, and Flask-Login caches
        # the user on it; clear it so the next client isn't treated as this user.
        return _FreshUserClient(client)

    return do_login


class _FreshUserClient:
    def __init__(self, client):
        self._client = client

    def _call(self, method, *args, **kwargs):
        from flask import g

        g.pop("_login_user", None)
        response = getattr(self._client, method)(*args, **kwargs)
        g.pop("_login_user", None)
        db.session.expire_all()
        return response

    def get(self, *args, **kwargs):
        return self._call("get", *args, **kwargs)

    def post(self, *args, **kwargs):
        return self._call("post", *args, **kwargs)
