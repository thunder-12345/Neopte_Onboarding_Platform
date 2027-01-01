import pytest

from project import db
from project.models import Document, User

BOARD_ONLY = ["/board/dashboard", "/user/list", "/pending/hours", "/pending/documents",
              "/pending/tasks", "/notification", "/create/task"]
MEMBER_PAGES = ["/hours/log", "/specific/log/hours", "/specific/log/document",
                "/documents/status", "/tasks/status", "/my/tasks", "/policies"]


@pytest.mark.parametrize("path", BOARD_ONLY + MEMBER_PAGES + ["/admin/dashboard", "/edit/profile"])
def test_anonymous_visitors_are_sent_to_login(app, path):
    response = app.test_client().get(path)
    assert response.status_code == 302
    assert "/login" in response.location


@pytest.mark.parametrize("path", BOARD_ONLY)
def test_volunteers_cannot_open_board_pages(make_user, login, path):
    response = login(make_user("volunteer")).get(path)
    assert response.status_code == 302
    assert response.location.endswith("/volunteer/dashboard")


@pytest.mark.parametrize("path", BOARD_ONLY)
def test_board_members_can_open_board_pages(make_user, login, path):
    assert login(make_user("board")).get(path).status_code == 200


@pytest.mark.parametrize("role", ["volunteer", "intern"])
@pytest.mark.parametrize("path", MEMBER_PAGES + ["/edit/profile"])
def test_members_can_open_their_own_pages(make_user, login, role, path):
    assert login(make_user(role)).get(path).status_code == 200


def test_new_accounts_have_no_member_access(make_user, login):
    assert login(make_user("user")).get("/my/tasks").status_code == 302


def test_volunteers_cannot_read_another_members_documents(make_user, login):
    other = make_user("volunteer", "Other Person")
    db.session.add(Document(filename="private-letter.pdf", doctype="application/pdf", user=other))
    db.session.commit()
    page = login(make_user("volunteer")).get(f"/specific/log/document?user_id={other.id}")
    assert b"private-letter.pdf" not in page.data


def test_board_can_change_a_members_role(make_user, login):
    member = make_user("user", "Newcomer")
    login(make_user("board")).post("/upgrade/user", data={"user_id": member.id, "role_choice": "intern"})
    assert db.session.get(User, member.id).role == "intern"


@pytest.mark.parametrize("role", ["admin", "superuser", ""])
def test_roles_outside_the_offered_list_are_rejected(make_user, login, role):
    board = make_user("board")
    login(board).post("/upgrade/user", data={"user_id": board.id, "role_choice": role})
    assert db.session.get(User, board.id).role == "board"


def test_board_cannot_demote_or_delete_an_admin(make_user, login):
    admin_id = make_user("admin").id
    client = login(make_user("board"))
    client.post("/upgrade/user", data={"user_id": admin_id, "role_choice": "user"})
    assert db.session.get(User, admin_id).role == "admin"
    client.post("/delete/user", data={"user_id": admin_id, "user_name": "Admin"})
    assert db.session.get(User, admin_id) is not None
