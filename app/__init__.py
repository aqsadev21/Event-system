"""Application factory.

``create_app()`` builds a configured Flask app. Using a factory (instead of a
global ``app``) lets the tests create isolated apps with a throw-away database.
"""
import os
from datetime import date, datetime

from dotenv import load_dotenv
from flask import Flask, render_template
from sqlalchemy import event
from sqlalchemy.engine import Engine

from app.extensions import csrf, db, login_manager, migrate
from config import INSTANCE_DIR, config_by_name

# Sidebar navigation (endpoint, label, Bootstrap icon) — rendered with a Jinja loop in base.html
NAVIGATION = [
    ("Overview", [
        ("dashboard.index", "Dashboard", "speedometer2"),
        ("reports.index", "Reports", "bar-chart-line"),
    ]),
    ("Sales", [
        ("customers.index", "Customers", "people"),
        ("inquiries.index", "Inquiries", "chat-left-text"),
        ("quotations.index", "Quotations", "file-earmark-text"),
        ("packages.index", "Packages", "box2-heart"),
        ("services.index", "Services", "stars"),
    ]),
    ("Operations", [
        ("events.index", "Events & Bookings", "calendar-event"),
        ("events.calendar", "Booking Calendar", "calendar3"),
        ("venues.index", "Venues", "building"),
        ("menus.index", "Catering Menus", "egg-fried"),
        ("staff.index", "Staff", "person-badge"),
        ("tasks.index", "Tasks & Schedule", "check2-square"),
        ("transport.index", "Transport", "truck"),
    ]),
    ("Stock & Purchasing", [
        ("inventory.index", "Inventory", "boxes"),
        ("rentals.index", "Rental Orders", "arrow-left-right"),
        ("purchasing.orders", "Purchasing", "cart3"),
        ("vendors.index", "Vendors", "shop"),
    ]),
    ("Finance", [
        ("billing.index", "Invoices & Payments", "receipt"),
        ("expenses.index", "Expenses", "wallet2"),
        ("billing.closings", "Cash Closing", "cash-coin"),
    ]),
    ("Admin", [
        ("settings.index", "Settings", "gear"),
    ]),
]


@event.listens_for(Engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection, _record):
    """SQLite ignores foreign keys unless this PRAGMA is set on every connection."""
    if dbapi_connection.__class__.__module__.startswith("sqlite3"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def create_app(config_name=None):
    load_dotenv()
    config_name = config_name or os.environ.get("FLASK_CONFIG", "development")
    app = Flask(__name__, instance_path=INSTANCE_DIR)
    app.config.from_object(config_by_name[config_name])
    # config.py is imported before load_dotenv() runs, so read DATABASE_URL again here.
    # The testing config always keeps its in-memory database.
    if config_name != "testing" and os.environ.get("DATABASE_URL"):
        app.config["SQLALCHEMY_DATABASE_URI"] = os.environ["DATABASE_URL"]
    os.makedirs(app.instance_path, exist_ok=True)

    db.init_app(app)
    migrate.init_app(app, db, render_as_batch=True)   # batch mode: SQLite-friendly ALTERs
    csrf.init_app(app)
    login_manager.init_app(app)

    from app import models  # noqa: F401  (registers all 47 tables)

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(models.User, int(user_id))

    register_blueprints(app)
    register_template_helpers(app)
    register_error_handlers(app)

    from app.cli import register_cli
    register_cli(app)
    return app


def register_blueprints(app):
    from app.routes import ALL_BLUEPRINTS
    for blueprint in ALL_BLUEPRINTS:
        app.register_blueprint(blueprint)


def register_template_helpers(app):
    from app.utils import PER_PAGE_OPTIONS, get_per_page

    @app.template_filter("money")
    def money_filter(value):
        return f"{app.config['CURRENCY']} {float(value or 0):,.0f}"

    @app.template_filter("date")
    def date_filter(value, fmt="%d %b %Y"):
        return value.strftime(fmt) if isinstance(value, (date, datetime)) else "—"

    @app.template_filter("time")
    def time_filter(value):
        return value.strftime("%I:%M %p") if value else "—"

    @app.template_filter("status_color")
    def status_color(status):
        colors = {
            "success": {"Active", "Confirmed", "Completed", "Paid", "Approved", "Converted", "Done", "Received",
                        "Available", "Served", "Delivered", "Returned", "Closed", "Setup Complete", "IN", "RETURN"},
            "warning": {"Pending", "Partially Paid", "In Progress", "Contacted", "Sent", "Quoted", "Planned",
                        "Reserved", "Dispatched", "Ordered", "Draft", "Medium"},
            "danger": {"Cancelled", "Inactive", "Unpaid", "Rejected", "Lost", "Maintenance", "High", "OUT", "DAMAGE"},
        }
        for color, statuses in colors.items():
            if status in statuses:
                return color
        return "secondary"

    @app.context_processor
    def inject_globals():
        return {"NAVIGATION": NAVIGATION, "today": date.today(),
                "per_page": get_per_page(), "PER_PAGE_OPTIONS": PER_PAGE_OPTIONS}


def register_error_handlers(app):
    def render_error(code, title, message):
        return render_template("errors/error.html", code=code, title=title, message=message), code

    app.register_error_handler(403, lambda e: render_error(403, "Access denied", "You do not have permission to view this page."))
    app.register_error_handler(404, lambda e: render_error(404, "Page not found", "The page or record you requested does not exist."))

    @app.errorhandler(500)
    def server_error(_error):
        db.session.rollback()
        return render_error(500, "Something went wrong", "An unexpected error occurred. Please try again.")
