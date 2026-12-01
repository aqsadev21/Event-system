"""Catering menus, catering orders for events, and decoration designs."""
from app.extensions import db
from app.models.base import TimestampMixin, money


class Menu(TimestampMixin, db.Model):
    __tablename__ = "menus"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    cuisine = db.Column(db.String(60), nullable=False)
    price_per_head = db.Column(db.Float, nullable=False)
    description = db.Column(db.Text)
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    items = db.relationship("MenuItem", back_populates="menu", cascade="all, delete-orphan",
                            order_by="MenuItem.course")
    catering_orders = db.relationship("CateringOrder", back_populates="menu")

    __table_args__ = (db.CheckConstraint("price_per_head > 0", name="ck_menu_price"),)

    def __str__(self):
        return self.name


class MenuItem(db.Model):
    __tablename__ = "menu_items"
    COURSES = ["Starter", "Main Course", "Dessert", "Beverage"]

    id = db.Column(db.Integer, primary_key=True)
    menu_id = db.Column(db.Integer, db.ForeignKey("menus.id", ondelete="CASCADE"), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    course = db.Column(db.String(20), nullable=False)
    is_vegetarian = db.Column(db.Boolean, nullable=False, default=False)

    menu = db.relationship("Menu", back_populates="items")

    __table_args__ = (db.UniqueConstraint("menu_id", "name", name="uq_menu_item_name"),)


class CateringOrder(TimestampMixin, db.Model):
    __tablename__ = "catering_orders"
    STATUSES = ["Planned", "Confirmed", "Served"]

    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey("event_bookings.id", ondelete="CASCADE"), nullable=False)
    menu_id = db.Column(db.Integer, db.ForeignKey("menus.id"), nullable=False)
    guest_count = db.Column(db.Integer, nullable=False)
    price_per_head = db.Column(db.Float, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="Planned")
    notes = db.Column(db.Text)

    booking = db.relationship("EventBooking", back_populates="catering_orders")
    menu = db.relationship("Menu", back_populates="catering_orders")

    __table_args__ = (db.CheckConstraint("guest_count > 0", name="ck_catering_guests"),)

    @property
    def total(self):
        return money(self.guest_count * self.price_per_head)


class DecorationDesign(TimestampMixin, db.Model):
    __tablename__ = "decoration_designs"
    STATUSES = ["Draft", "Approved", "Setup Complete"]

    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey("event_bookings.id", ondelete="CASCADE"), nullable=False)
    vendor_id = db.Column(db.Integer, db.ForeignKey("vendors.id"))
    theme = db.Column(db.String(120), nullable=False)
    color_scheme = db.Column(db.String(120))
    budget = db.Column(db.Float, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="Draft")
    notes = db.Column(db.Text)

    booking = db.relationship("EventBooking", back_populates="decoration_designs")
    vendor = db.relationship("Vendor", back_populates="decoration_designs")
