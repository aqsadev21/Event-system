"""Packages (pre-built bundles of services) and quotations."""
from app.extensions import db
from app.models.base import TimestampMixin, money


class Package(TimestampMixin, db.Model):
    __tablename__ = "packages"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    event_type_id = db.Column(db.Integer, db.ForeignKey("event_types.id"))
    price = db.Column(db.Float, nullable=False)
    max_guests = db.Column(db.Integer, nullable=False)
    description = db.Column(db.Text)
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    event_type = db.relationship("EventType", back_populates="packages")
    items = db.relationship("PackageItem", back_populates="package", cascade="all, delete-orphan")
    quotations = db.relationship("Quotation", back_populates="package")
    bookings = db.relationship("EventBooking", back_populates="package")

    __table_args__ = (db.CheckConstraint("price >= 0", name="ck_package_price"),)

    @property
    def services_value(self):
        """What the included services would cost if bought separately."""
        return money(sum(i.quantity * i.service.unit_price for i in self.items))

    def __str__(self):
        return self.name


class PackageItem(db.Model):
    """Association object: services included in a package (M:N Package <-> Service)."""
    __tablename__ = "package_items"
    id = db.Column(db.Integer, primary_key=True)
    package_id = db.Column(db.Integer, db.ForeignKey("packages.id", ondelete="CASCADE"), nullable=False)
    service_id = db.Column(db.Integer, db.ForeignKey("services.id"), nullable=False)
    quantity = db.Column(db.Integer, nullable=False, default=1)

    package = db.relationship("Package", back_populates="items")
    service = db.relationship("Service", back_populates="package_items")

    __table_args__ = (
        db.UniqueConstraint("package_id", "service_id", name="uq_package_service"),
        db.CheckConstraint("quantity > 0", name="ck_package_item_qty"),
    )


class Quotation(TimestampMixin, db.Model):
    __tablename__ = "quotations"
    STATUSES = ["Draft", "Sent", "Approved", "Rejected", "Converted"]

    id = db.Column(db.Integer, primary_key=True)
    reference = db.Column(db.String(20), unique=True, nullable=False)
    customer_id = db.Column(db.Integer, db.ForeignKey("customers.id"), nullable=False)
    inquiry_id = db.Column(db.Integer, db.ForeignKey("inquiries.id", ondelete="SET NULL"))
    event_type_id = db.Column(db.Integer, db.ForeignKey("event_types.id"))
    package_id = db.Column(db.Integer, db.ForeignKey("packages.id"))
    event_date = db.Column(db.Date)
    guest_count = db.Column(db.Integer, nullable=False)
    valid_until = db.Column(db.Date, nullable=False)
    discount = db.Column(db.Float, nullable=False, default=0)
    tax_rate = db.Column(db.Float, nullable=False, default=0)   # percent, e.g. 16
    status = db.Column(db.String(20), nullable=False, default="Draft")
    notes = db.Column(db.Text)

    customer = db.relationship("Customer", back_populates="quotations")
    inquiry = db.relationship("Inquiry", back_populates="quotations")
    event_type = db.relationship("EventType", back_populates="quotations")
    package = db.relationship("Package", back_populates="quotations")
    items = db.relationship("QuotationItem", back_populates="quotation", cascade="all, delete-orphan")
    bookings = db.relationship("EventBooking", back_populates="quotation", foreign_keys="EventBooking.quotation_id")

    __table_args__ = (
        db.CheckConstraint("discount >= 0", name="ck_quotation_discount"),
        db.CheckConstraint("tax_rate >= 0 AND tax_rate <= 100", name="ck_quotation_tax"),
    )

    @property
    def subtotal(self):
        return money(sum(item.total for item in self.items))

    @property
    def tax_amount(self):
        return money((self.subtotal - (self.discount or 0)) * (self.tax_rate or 0) / 100)

    @property
    def total(self):
        return money(self.subtotal - (self.discount or 0) + self.tax_amount)


class QuotationItem(db.Model):
    __tablename__ = "quotation_items"
    id = db.Column(db.Integer, primary_key=True)
    quotation_id = db.Column(db.Integer, db.ForeignKey("quotations.id", ondelete="CASCADE"), nullable=False)
    service_id = db.Column(db.Integer, db.ForeignKey("services.id"))
    description = db.Column(db.String(200), nullable=False)
    quantity = db.Column(db.Integer, nullable=False, default=1)
    unit_price = db.Column(db.Float, nullable=False)

    quotation = db.relationship("Quotation", back_populates="items")
    service = db.relationship("Service", back_populates="quotation_items")

    __table_args__ = (db.CheckConstraint("quantity > 0", name="ck_quotation_item_qty"),)

    @property
    def total(self):
        return money(self.quantity * self.unit_price)
