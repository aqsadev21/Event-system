"""Application startup, schema size, relationships, migrations and persistence."""
import os

import pytest
from flask_migrate import upgrade
from sqlalchemy import inspect

from app import create_app
from app.extensions import db
from app.models import Customer, CustomerContact, EventBooking, Inquiry, Role, User


def test_app_starts_with_testing_config(app):
    assert app.config["TESTING"] is True
    assert app.config["SQLALCHEMY_DATABASE_URI"] == "sqlite:///:memory:"
    assert len(app.blueprints) >= 20


def test_login_page_renders(client):
    response = client.get("/auth/login")
    assert response.status_code == 200
    assert b"Welcome back" in response.data


def test_database_has_at_least_40_tables(app):
    tables = inspect(db.engine).get_table_names()
    assert len(tables) >= 40, tables
    assert len(tables) == 47


def test_every_table_has_a_primary_key_and_is_connected(app):
    """No isolated tables: every table has a FK or is referenced by one."""
    inspector = inspect(db.engine)
    tables = inspector.get_table_names()
    referenced = {fk["referred_table"] for t in tables for fk in inspector.get_foreign_keys(t)}
    for table in tables:
        assert inspector.get_pk_constraint(table)["constrained_columns"], f"{table} has no primary key"
        assert inspector.get_foreign_keys(table) or table in referenced, f"{table} is isolated"


def test_many_to_many_relationships(app):
    """User<->Role and Role<->Permission go through association tables."""
    admin = db.session.scalar(db.select(User).where(User.email == "admin@example.com"))
    admin_role = db.session.scalar(db.select(Role).where(Role.name == "Administrator"))
    assert admin_role in admin.roles
    assert admin in admin_role.users
    assert admin.has_permission("manage_settings")
    assert {p.code for p in admin_role.permissions} >= {"manage_settings", "manage_finance"}


def test_one_to_many_cascade_delete(app, sample):
    customer = sample["customer"]
    customer.contacts.append(CustomerContact(name="Father", relation="Father", phone="0300-0000000"))
    customer.inquiries.append(Inquiry(event_type=sample["event_type"], guest_count=100, budget=1000))
    db.session.commit()
    db.session.delete(customer)
    db.session.commit()
    assert db.session.scalar(db.select(db.func.count(CustomerContact.id))) == 0
    assert db.session.scalar(db.select(db.func.count(Inquiry.id))) == 0


def test_unique_constraint_enforced_by_database(app, sample):
    db.session.add(Customer(name="Copy", email="sara@example.com", phone="0300-0000000", city="Lahore"))
    with pytest.raises(Exception):
        db.session.commit()
    db.session.rollback()


def test_migrations_create_all_tables(tmp_path):
    """Running `flask db upgrade` on an empty database builds the full schema."""
    db_file = tmp_path / "migrated.db"
    os.environ["DATABASE_URL"] = f"sqlite:///{db_file}"
    try:
        app = create_app("development")
        migrations_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "migrations")
        with app.app_context():
            upgrade(directory=migrations_dir)
            tables = set(inspect(db.engine).get_table_names()) - {"alembic_version"}
            assert len(tables) == 47
            db.session.remove()
            db.engine.dispose()
    finally:
        os.environ.pop("DATABASE_URL")


def test_data_persists_across_app_restarts(tmp_path):
    """A record saved by one app instance is still there when a new instance starts."""
    db_file = tmp_path / "persist.db"
    os.environ["DATABASE_URL"] = f"sqlite:///{db_file}"
    try:
        first = create_app("development")
        with first.app_context():
            db.create_all()
            db.session.add(Customer(name="Persistent Person", email="persist@example.com", phone="0300-1234567", city="Lahore"))
            db.session.commit()
            db.engine.dispose()
        second = create_app("development")          # simulates restarting the server
        with second.app_context():
            saved = db.session.scalar(db.select(Customer).where(Customer.email == "persist@example.com"))
            assert saved is not None and saved.name == "Persistent Person"
            db.session.remove()
            db.engine.dispose()
    finally:
        os.environ.pop("DATABASE_URL")


def test_unknown_record_returns_404(auth_client):
    assert auth_client.get("/customers/9999").status_code == 404
    assert b"Page not found" in auth_client.get("/events/9999").data


def test_booking_links_many_tables(app, sample):
    """EventBooking is the hub: it references customer, event type, venue and creator."""
    columns = {fk["referred_table"] for fk in inspect(db.engine).get_foreign_keys("event_bookings")}
    assert {"customers", "event_types", "venues", "packages", "quotations", "users"} <= columns
    assert EventBooking.__table__.c.reference.unique
