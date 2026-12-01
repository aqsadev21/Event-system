"""Master data shared by many modules: branches, event types and services."""
from app.extensions import db
from app.models.base import TimestampMixin


class Branch(TimestampMixin, db.Model):
    __tablename__ = "branches"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    city = db.Column(db.String(60), nullable=False)
    address = db.Column(db.String(255))
    phone = db.Column(db.String(30))
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    users = db.relationship("User", back_populates="branch")
    customers = db.relationship("Customer", back_populates="branch")
    venues = db.relationship("Venue", back_populates="branch")
    staff = db.relationship("Staff", back_populates="branch")
    expenses = db.relationship("Expense", back_populates="branch")
    cash_closings = db.relationship("CashClosing", back_populates="branch", cascade="all, delete-orphan")

    def __str__(self):
        return self.name


class EventType(db.Model):
    __tablename__ = "event_types"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(60), unique=True, nullable=False)
    description = db.Column(db.String(255))

    inquiries = db.relationship("Inquiry", back_populates="event_type")
    bookings = db.relationship("EventBooking", back_populates="event_type")
    packages = db.relationship("Package", back_populates="event_type")
    quotations = db.relationship("Quotation", back_populates="event_type")

    def __str__(self):
        return self.name


class Service(TimestampMixin, db.Model):
    """A sellable service (catering, decoration, sound…). Linked M:N to
    packages, events and vendors through PackageItem, EventService, VendorService."""
    __tablename__ = "services"
    CATEGORIES = ["Venue", "Catering", "Decoration", "Photography", "Sound & Lighting", "Transport", "Other"]

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    category = db.Column(db.String(40), nullable=False)
    unit_price = db.Column(db.Float, nullable=False, default=0)
    unit = db.Column(db.String(30), nullable=False, default="per event")
    description = db.Column(db.Text)
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    package_items = db.relationship("PackageItem", back_populates="service")
    event_services = db.relationship("EventService", back_populates="service")
    vendor_services = db.relationship("VendorService", back_populates="service")
    quotation_items = db.relationship("QuotationItem", back_populates="service")

    __table_args__ = (db.CheckConstraint("unit_price >= 0", name="ck_service_price_positive"),)

    def __str__(self):
        return self.name
