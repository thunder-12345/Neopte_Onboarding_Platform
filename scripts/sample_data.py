"""Loads the app against a throwaway SQLite file filled with made-up people.

Import this before anything from `app` or `project`. It replaces DATABASE_URL and
the R2 settings, so scripts built on it can never reach the production database
or file storage, whatever is in the environment or .env.
"""
import atexit
import os
import random
import shutil
import sys
import tempfile
from datetime import date, datetime, time, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_directory = tempfile.mkdtemp(prefix="neopte-sample-")
atexit.register(shutil.rmtree, _directory, ignore_errors=True)
os.environ.update(
    DATABASE_URL=f"sqlite:///{_directory}/sample.db", SECRET_KEY="sample-only",
    R2_ACCOUNT_ID="sample", R2_ACCESS_KEY_ID="sample", R2_SECRET_ACCESS_KEY="sample",
)

from app import app  # noqa: E402
from project import db  # noqa: E402
from project.models import Hours, Task, TaskAssignment, User  # noqa: E402

PASSWORD = "sample-password"
FIRST = ["Avery", "Jordan", "Riley", "Casey", "Morgan", "Quinn", "Rowan", "Skyler", "Emerson", "Parker"]
LAST = ["Nguyen", "Garcia", "Patel", "Okafor", "Kim", "Silva", "Haddad", "Novak", "Reyes", "Larsen"]


def build(members=8, records_each=6):
    """Creates one admin, one board member and `members` interns/volunteers."""
    rng = random.Random(42)
    with app.app_context():
        db.create_all()

        def add_user(name, email, role):
            user = User(name=name, email=email, password=PASSWORD)
            user.role = role
            db.session.add(user)
            return user

        add_user("Sample Admin", "admin@example.com", "admin")
        board = add_user("Sample Board", "board@example.com", "board")
        people = [
            add_user(f"{FIRST[i % 10]} {LAST[i // 10 % 10]}", f"member{i}@example.com",
                     "intern" if i % 2 == 0 else "volunteer")
            for i in range(members)
        ]
        db.session.flush()

        tasks = [
            Task(title=f"Sample project {n + 1}", description="Made-up task", classification="project",
                 assigned_role="specific", created_by=board.id)
            for n in range(records_each)
        ]
        db.session.add_all(tasks)
        db.session.flush()

        for person in people:
            for n, task in enumerate(tasks):
                status = ["graded", "graded", "done", "pending"][n % 4]
                amount = rng.choice([1.5, 2.0, 3.0])
                approved = n % 3 != 2
                db.session.add(Hours("Food drive", date.today() - timedelta(days=n), time(9), time(12), amount,
                                     "Sorting donations", person, "Approved" if approved else "Pending"))
                if approved:
                    person.total_hours = (person.total_hours or 0) + amount
                graded = {"score": rng.randint(38, 50), "score_denominator": 50} if status == "graded" else {}
                db.session.add(TaskAssignment(task_id=task.id, user_id=person.id, status=status,
                                              due_date=datetime.now() + timedelta(days=3 * n - 5), **graded))
        db.session.commit()
    return app


def login(email):
    client = app.test_client()
    app.config["WTF_CSRF_ENABLED"] = False
    response = client.post("/login", data={"email": email, "password": PASSWORD})
    assert response.status_code == 302, "sample login failed"
    return client
