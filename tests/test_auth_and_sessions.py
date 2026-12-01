"""Registration, login/logout, sessions, cookies and access control."""
import pytest

from app.extensions import db
from app.models import ActivityLog, User
from tests.conftest import ADMIN_EMAIL, ADMIN_PASSWORD, login, make_user

PROTECTED_PAGES = ["/", "/customers/", "/inquiries/", "/events/", "/events/calendar", "/venues/", "/quotations/",
                   "/packages/", "/services/", "/menus/", "/vendors/", "/inventory/", "/rentals/",
                   "/purchasing/orders", "/staff/", "/tasks/", "/transport/", "/billing/", "/expenses/",
                   "/reports/", "/settings/"]


def register(client, **overrides):
    data = {"name": "New Person", "email": "new@example.com", "password": "Secret123", "confirm_password": "Secret123"}
    data.update(overrides)
    return client.post("/auth/register", data=data)


def test_register_creates_user_with_hashed_password(client, app):
    response = register(client)
    assert response.status_code == 302 and response.headers["Location"].endswith("/auth/login")   # PRG
    user = db.session.scalar(db.select(User).where(User.email == "new@example.com"))
    assert user is not None
    assert user.password_hash != "Secret123" and user.check_password("Secret123")
    assert user.has_role("Staff")


def test_register_rejects_duplicate_email(client):
    response = register(client, email=ADMIN_EMAIL)
    assert response.status_code == 200
    assert b"An account with this email already exists." in response.data


@pytest.mark.parametrize("field, value, message", [
    ("email", "not-an-email", b"Enter a valid email address."),
    ("password", "short1", b"at least 8 characters"),
    ("confirm_password", "Different123", b"Passwords must match."),
    ("name", "", b"This field is required."),
])
def test_register_server_side_validation(client, field, value, message):
    response = register(client, **{field: value})
    assert response.status_code == 200 and message in response.data
    assert db.session.scalar(db.select(db.func.count(User.id))) == 1      # only the admin exists


def test_login_success_sets_session_and_redirects(client):
    response = login(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    assert response.status_code == 302 and response.headers["Location"] == "/"
    with client.session_transaction() as session:
        assert session["_user_id"] == "1"             # Flask-Login stores the user id in the session
        assert "login_at" in session
        assert session.permanent is True
    assert client.get("/").status_code == 200


def test_login_with_wrong_password_fails(client):
    response = login(client, ADMIN_EMAIL, "wrong-password")
    assert response.status_code == 200 and b"Invalid email or password." in response.data
    with client.session_transaction() as session:
        assert "_user_id" not in session


def test_inactive_user_cannot_log_in(client, app):
    make_user("off@example.com", "Secret123", active=False)
    response = login(client, "off@example.com", "Secret123")
    assert b"deactivated" in response.data


def test_remember_me_sets_cookie(client):
    response = login(client, ADMIN_EMAIL, ADMIN_PASSWORD, remember=True)
    cookies = response.headers.getlist("Set-Cookie")
    remember = next(c for c in cookies if c.startswith("remember_token="))
    assert "HttpOnly" in remember


def test_session_cookie_is_http_only(client):
    response = login(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    session_cookie = next(c for c in response.headers.getlist("Set-Cookie") if c.startswith("session="))
    assert "HttpOnly" in session_cookie and "SameSite=Lax" in session_cookie


def test_logout_requires_post_and_clears_session(auth_client):
    assert auth_client.get("/auth/logout").status_code == 405          # GET not allowed
    response = auth_client.post("/auth/logout")
    assert response.status_code == 302
    with auth_client.session_transaction() as session:
        assert "_user_id" not in session
    assert auth_client.get("/customers/").status_code == 302


@pytest.mark.parametrize("url", PROTECTED_PAGES)
def test_unauthenticated_users_are_redirected_to_login(client, url):
    response = client.get(url)
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


@pytest.mark.parametrize("url", PROTECTED_PAGES)
def test_logged_in_user_can_open_every_module(auth_client, url):
    assert auth_client.get(url).status_code == 200


def test_unauthenticated_post_cannot_change_data(client, app):
    client.post("/customers/create", data={"name": "Hacker", "email": "h@example.com"})
    assert db.session.scalar(db.select(db.func.count(User.id))) == 1


def test_staff_role_gets_403_on_settings(client, app):
    make_user("staff@example.com", "Secret123", "Staff")
    login(client, "staff@example.com", "Secret123")
    assert client.get("/settings/").status_code == 403
    assert client.get("/customers/").status_code == 200


def test_next_parameter_only_allows_local_redirects(client):
    response = client.post("/auth/login?next=https://evil.example.com/", data={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert response.headers["Location"] == "/"
    client.post("/auth/logout")
    response = client.post("/auth/login?next=/customers/", data={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert response.headers["Location"] == "/customers/"


def test_recently_viewed_events_are_stored_in_session(auth_client, sample):
    from tests.conftest import booking_data
    auth_client.post("/events/create", data=booking_data(sample))
    auth_client.get("/events/1")
    with auth_client.session_transaction() as session:
        assert session["recent_events"] == [1]
    assert b"Sara &amp; Ahmed Wedding" in auth_client.get("/").data


def test_per_page_preference_cookie(auth_client):
    response = auth_client.post("/preferences/per-page", data={"per_page": "25"})
    assert response.status_code == 302
    cookie = next(c for c in response.headers.getlist("Set-Cookie") if c.startswith("per_page="))
    assert "per_page=25" in cookie and "HttpOnly" in cookie
    assert b'<option value="25" selected>' in auth_client.get("/customers/").data
    assert auth_client.post("/preferences/per-page", data={"per_page": "999"}).status_code == 400


def test_login_is_written_to_activity_log(auth_client):
    log = db.session.scalar(db.select(ActivityLog).where(ActivityLog.action == "login"))
    assert log is not None and ADMIN_EMAIL in log.description


def test_csrf_protection_is_enabled_outside_tests():
    from app import create_app
    app = create_app("development")
    assert app.config["WTF_CSRF_ENABLED"] is True
    client = app.test_client()
    response = client.post("/auth/login", data={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert response.status_code == 400                      # missing CSRF token is rejected
