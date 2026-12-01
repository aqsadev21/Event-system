"""Shared pytest fixtures.

Every test gets a brand-new app with an in-memory SQLite database, so tests
never touch instance/eventpro.db and cannot affect each other.
"""
from datetime import date, time, timedelta

import pytest

from app import create_app
from app.cli import seed_roles
from app.extensions import db
from app.models import Branch, Customer, EventType, InventoryCategory, InventoryItem, Role, Service, Staff, User, Venue

ADMIN_EMAIL, ADMIN_PASSWORD = "admin@example.com", "Admin@123"


@pytest.fixture
def app():
    app = create_app("testing")
    with app.app_context():
        db.create_all()
        seed_roles()
        make_user(ADMIN_EMAIL, ADMIN_PASSWORD, "Administrator")
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def auth_client(client):
    """A test client that is already logged in as the administrator."""
    login(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    return client


# ------------------------------------------------------------------ helpers
def make_user(email, password, role_name="Staff", name="Test User", active=True):
    user = User(name=name, email=email, active=active)
    user.set_password(password)
    user.roles.append(db.session.scalar(db.select(Role).where(Role.name == role_name)))
    db.session.add(user)
    db.session.commit()
    return user


def login(client, email, password, remember=False):
    data = {"email": email, "password": password}
    if remember:
        data["remember"] = "y"
    return client.post("/auth/login", data=data)


@pytest.fixture
def sample(app):
    """A small, connected data set: branch, customer, event type, venue, service, staff, stock item."""
    branch = Branch(name="Lahore Main", city="Lahore")
    customer = Customer(name="Sara Khan", email="sara@example.com", phone="0301-1234567", city="Lahore", branch=branch)
    other_customer = Customer(name="Ali Raza", email="ali@example.com", phone="0302-1234567", city="Karachi")
    wedding = EventType(name="Wedding")
    venue = Venue(name="Emerald Hall", location="Gulberg", capacity=300, base_price=180000, branch=branch)
    service = Service(name="Photography", category="Photography", unit_price=60000)
    staff = Staff(name="Bilal Ahmed", phone="0300-1111111", designation="Supervisor", daily_wage=3000,
                  joined_on=date.today() - timedelta(days=30))
    category = InventoryCategory(name="Furniture")
    item = InventoryItem(sku="CHR-001", name="Banquet Chair", category=category, quantity_on_hand=100,
                         reorder_level=10, unit_cost=3500, is_rentable=True, rental_rate=60)
    db.session.add_all([branch, customer, other_customer, wedding, venue, service, staff, category, item])
    db.session.commit()
    return {"branch": branch, "customer": customer, "other_customer": other_customer, "event_type": wedding,
            "venue": venue, "service": service, "staff": staff, "category": category, "item": item}


def booking_data(sample, **overrides):
    """Valid form data for creating an event booking (override any field)."""
    data = {
        "title": "Sara & Ahmed Wedding", "customer_id": sample["customer"].id,
        "event_type_id": sample["event_type"].id, "venue_id": sample["venue"].id, "package_id": 0,
        "event_date": (date.today() + timedelta(days=10)).isoformat(),
        "start_time": "18:00", "end_time": "23:00", "guest_count": 250, "status": "Confirmed", "notes": "",
    }
    data.update(overrides)
    return data


FUTURE = date.today() + timedelta(days=10)
EVENING = (time(18), time(23))
