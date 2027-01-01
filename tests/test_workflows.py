import io
from datetime import date, datetime, time, timedelta

import pytest

from project import db
from project.models import ActivityLog, Document, Hours, Task, TaskAssignment, User


def add_hours(user, amount=3.0):
    log = Hours("Food drive", date.today(), time(9), time(12), amount, "Sorting", user)
    db.session.add(log)
    db.session.commit()
    return log.id


def add_assignment(user, creator, classification="project", **fields):
    task_fields = {"skip_review": fields.pop("skip_review", False)}
    task = Task(title="Write report", description="Summary", classification=classification,
                assigned_role="specific", created_by=creator.id, **task_fields)
    db.session.add(task)
    db.session.commit()
    assignment = TaskAssignment(task_id=task.id, user_id=user.id,
                                due_date=datetime.now() + timedelta(days=3), **fields)
    db.session.add(assignment)
    db.session.commit()
    return assignment.id


# --- accounts ---------------------------------------------------------------

def test_registration_creates_an_unprivileged_account(app):
    app.test_client().post("/register", data={
        "name": "Sam Lee", "email": "sam@example.com", "password": "pw", "confirm_pass": "pw"})
    user = User.query.filter_by(email="sam@example.com").one()
    assert user.role == "user"
    assert user.password_hash != "pw"


@pytest.mark.parametrize("change", [{"confirm_pass": "different"}, {"name": "Sam 2"}, {"email": "nope"}])
def test_invalid_registration_is_rejected(app, change):
    form = {"name": "Sam Lee", "email": "sam@example.com", "password": "pw", "confirm_pass": "pw", **change}
    app.test_client().post("/register", data=form)
    assert User.query.count() == 0


def test_wrong_password_does_not_log_in(app, make_user):
    user = make_user("volunteer")
    client = app.test_client()
    assert client.post("/login", data={"email": user.email, "password": "wrong"}).status_code == 200


# --- hours ------------------------------------------------------------------

def test_logged_hours_start_pending(make_user, login):
    user = make_user("volunteer")
    login(user).post("/hours/log", data={
        "activity_name": "Food drive", "date": "2026-05-01", "start_time": "09:00",
        "end_time": "12:00", "amount": "3", "description": "Sorting"})
    log = Hours.query.one()
    assert (log.status, log.amount, log.user_id) == ("Pending", 3.0, user.id)
    assert db.session.get(User, user.id).total_hours == 0


def test_hours_count_once_however_often_they_are_approved(make_user, login):
    user = make_user("volunteer")
    log_id = add_hours(user)
    client = login(make_user("board"))
    for _ in range(2):
        client.post("/hours/log/update_status/", data={"log_id": log_id, "new_status": "Approved"})
    assert db.session.get(User, user.id).total_hours == 3


def test_denying_approved_hours_takes_them_back(make_user, login):
    user = make_user("volunteer")
    log_id = add_hours(user)
    client = login(make_user("board"))
    for status in ("Approved", "Denied"):
        client.post("/hours/log/update_status/", data={"log_id": log_id, "new_status": status})
    assert db.session.get(User, user.id).total_hours == 0
    assert db.session.get(Hours, log_id).status == "Denied"


@pytest.mark.parametrize("path,field", [("/hours/log/update_status/", "log_id"),
                                        ("/documents/update_status/", "doc_id")])
def test_updating_a_missing_record_does_not_crash(make_user, login, path, field):
    response = login(make_user("board")).post(path, data={field: 999, "new_status": "Approved"})
    assert response.status_code == 302


# --- documents --------------------------------------------------------------

def test_pdf_upload_is_stored_and_logged(make_user, login, r2):
    login(make_user("volunteer")).post("/documents/status", data={
        "file": (io.BytesIO(b"%PDF-1.4"), "form.pdf"), "description": "Waiver"})
    document = Document.query.one()
    assert r2.objects[document.filename] == b"%PDF-1.4"
    assert ActivityLog.query.filter_by(action="document_uploaded").count() == 1


def test_non_pdf_upload_is_refused(make_user, login, r2):
    login(make_user("volunteer")).post("/documents/status", data={"file": (io.BytesIO(b"x"), "run.exe")})
    assert Document.query.count() == 0
    assert r2.objects == {}


# --- tasks and grading ------------------------------------------------------

def test_project_goes_from_pending_to_done_to_graded(make_user, login):
    member, board = make_user("intern"), make_user("board")
    assignment_id = add_assignment(member, board)
    login(member).post(f"/task/complete/{assignment_id}", data={"completion_comments": "Finished"})
    assert db.session.get(TaskAssignment, assignment_id).status == "done"
    login(board).post(f"/task/grade/{assignment_id}", data={"score": "47", "score_denominator": "50"})
    graded = db.session.get(TaskAssignment, assignment_id)
    assert (graded.status, graded.score, graded.score_denominator) == ("graded", 47, 50)


def test_skip_review_reminders_complete_immediately(make_user, login):
    member, board = make_user("intern"), make_user("board")
    assignment_id = add_assignment(member, board, "reminder", skip_review=True)
    login(member).post(f"/task/complete/{assignment_id}")
    assert db.session.get(TaskAssignment, assignment_id).status == "graded"


def test_required_upload_cannot_be_skipped(make_user, login, r2):
    member, board = make_user("intern"), make_user("board")
    assignment_id = add_assignment(member, board, upload=True)
    client = login(member)
    client.post(f"/task/complete/{assignment_id}")
    assert db.session.get(TaskAssignment, assignment_id).status == "pending"
    client.post(f"/task/complete/{assignment_id}", data={"completion_file": (io.BytesIO(b"%PDF"), "work.pdf")})
    assert db.session.get(TaskAssignment, assignment_id).status == "done"
    assert list(r2.objects) == [f"task_{assignment_id}_work.pdf"]


def test_members_cannot_complete_or_open_someone_elses_task(make_user, login):
    owner, other, board = make_user("intern"), make_user("volunteer"), make_user("board")
    assignment_id = add_assignment(owner, board, filename="work.pdf")
    client = login(other)
    client.post(f"/task/complete/{assignment_id}")
    assert db.session.get(TaskAssignment, assignment_id).status == "pending"
    assert client.get(f"/task/file/view/{assignment_id}").status_code == 403


def test_weekly_reminder_creates_one_assignment_per_week(make_user, login):
    make_user("intern")
    client = login(make_user("board"))
    start = date.today() + timedelta(days=1)
    client.post("/create/task", data={
        "title": "Weekly check-in", "description": "Say hi", "classification": "reminder",
        "assigned_role": "intern", "is_recurring": "y", "recurrence_frequency": "weekly",
        "recurrence_end_date": (start + timedelta(weeks=3)).isoformat()})
    client.post("/create/task", data={"due_date": start.isoformat()})
    due = sorted(a.due_date.date() for a in TaskAssignment.query.all())
    assert due == [start + timedelta(weeks=n) for n in range(4)]


# --- reports ----------------------------------------------------------------

def test_dashboard_average_uses_each_tasks_denominator(make_user, login):
    member, board = make_user("intern"), make_user("board")
    add_assignment(member, board, status="graded", score=47, score_denominator=50)  # 94%
    add_assignment(member, board, status="graded", score=8, score_denominator=10)   # 80%
    page = login(member).get("/intern/dashboard").get_data(as_text=True)
    assert "87.0" in page
    assert "94.0" in page


@pytest.mark.parametrize("path", ["/certificate/view", "/certificate/download", "/grades/view", "/grades/download"])
def test_reports_are_pdfs(make_user, login, path):
    member, board = make_user("intern"), make_user("board")
    add_assignment(member, board, status="graded", score=47, score_denominator=50)
    response = login(member).get(path)
    assert response.mimetype == "application/pdf"
    assert response.data.startswith(b"%PDF")
