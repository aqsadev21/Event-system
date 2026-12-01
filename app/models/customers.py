"""Customers, their contacts, inquiries (leads) and follow-ups."""
from app.extensions import db
from app.models.base import TimestampMixin, local_now


class Customer(TimestampMixin, db.Model):
    __tablename__ = "customers"
    STATUSES = ["Active", "Inactive"]

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    phone = db.Column(db.String(30), nullable=False)
    city = db.Column(db.String(60), nullable=False)
    address = db.Column(db.String(255))
    status = db.Column(db.String(20), nullable=False, default="Active")
    notes = db.Column(db.Text)
    branch_id = db.Column(db.Integer, db.ForeignKey("branches.id"))

    branch = db.relationship("Branch", back_populates="customers")
    # cascade: deleting a customer removes contacts & inquiries that only belong to them
    contacts = db.relationship("CustomerContact", back_populates="customer", cascade="all, delete-orphan")
    inquiries = db.relationship("Inquiry", back_populates="customer", cascade="all, delete-orphan")
    bookings = db.relationship("EventBooking", back_populates="customer")
    quotations = db.relationship("Quotation", back_populates="customer")
    invoices = db.relationship("Invoice", back_populates="customer")
    rental_orders = db.relationship("RentalOrder", back_populates="customer")

    def __str__(self):
        return self.name


class CustomerContact(db.Model):
    __tablename__ = "customer_contacts"
    id = db.Column(db.Integer, primary_key=True)
    customer_id = db.Column(db.Integer, db.ForeignKey("customers.id", ondelete="CASCADE"), nullable=False)
    name = db.Column(db.String(120), nullable=False)
    relation = db.Column(db.String(60), nullable=False)
    phone = db.Column(db.String(30), nullable=False)
    email = db.Column(db.String(120))

    customer = db.relationship("Customer", back_populates="contacts")


class Inquiry(TimestampMixin, db.Model):
    __tablename__ = "inquiries"
    STATUSES = ["New", "Contacted", "Quoted", "Converted", "Lost"]
    SOURCES = ["Walk-in", "Phone", "Website", "Referral", "Social Media"]

    id = db.Column(db.Integer, primary_key=True)
    customer_id = db.Column(db.Integer, db.ForeignKey("customers.id", ondelete="CASCADE"), nullable=False)
    event_type_id = db.Column(db.Integer, db.ForeignKey("event_types.id"), nullable=False)
    event_date = db.Column(db.Date)
    guest_count = db.Column(db.Integer, nullable=False)
    budget = db.Column(db.Float, nullable=False, default=0)
    source = db.Column(db.String(30), nullable=False, default="Phone")
    status = db.Column(db.String(20), nullable=False, default="New")
    notes = db.Column(db.Text)

    customer = db.relationship("Customer", back_populates="inquiries")
    event_type = db.relationship("EventType", back_populates="inquiries")
    follow_ups = db.relationship("FollowUp", back_populates="inquiry", cascade="all, delete-orphan",
                                 order_by="FollowUp.follow_up_date.desc()")
    quotations = db.relationship("Quotation", back_populates="inquiry")

    __table_args__ = (db.CheckConstraint("guest_count > 0", name="ck_inquiry_guests_positive"),)


class FollowUp(db.Model):
    __tablename__ = "follow_ups"
    METHODS = ["Call", "Meeting", "Email", "WhatsApp"]

    id = db.Column(db.Integer, primary_key=True)
    inquiry_id = db.Column(db.Integer, db.ForeignKey("inquiries.id", ondelete="CASCADE"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"))
    follow_up_date = db.Column(db.Date, nullable=False)
    method = db.Column(db.String(20), nullable=False)
    outcome = db.Column(db.String(255), nullable=False)
    next_action_date = db.Column(db.Date)
    created_at = db.Column(db.DateTime, nullable=False, default=local_now)

    inquiry = db.relationship("Inquiry", back_populates="follow_ups")
    user = db.relationship("User")
