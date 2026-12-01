"""Event bookings — the central table most other modules link to."""
from app.extensions import db
from app.models.base import TimestampMixin, money


class EventBooking(TimestampMixin, db.Model):
    __tablename__ = "event_bookings"
    STATUSES = ["Pending", "Confirmed", "Completed", "Cancelled"]

    id = db.Column(db.Integer, primary_key=True)
    reference = db.Column(db.String(20), unique=True, nullable=False)
    title = db.Column(db.String(150), nullable=False)
    customer_id = db.Column(db.Integer, db.ForeignKey("customers.id"), nullable=False)
    event_type_id = db.Column(db.Integer, db.ForeignKey("event_types.id"), nullable=False)
    venue_id = db.Column(db.Integer, db.ForeignKey("venues.id"), nullable=False)
    package_id = db.Column(db.Integer, db.ForeignKey("packages.id"))
    quotation_id = db.Column(db.Integer, db.ForeignKey("quotations.id"))
    event_date = db.Column(db.Date, nullable=False, index=True)
    start_time = db.Column(db.Time, nullable=False)
    end_time = db.Column(db.Time, nullable=False)
    guest_count = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="Pending")
    notes = db.Column(db.Text)
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"))

    customer = db.relationship("Customer", back_populates="bookings")
    event_type = db.relationship("EventType", back_populates="bookings")
    venue = db.relationship("Venue", back_populates="bookings")
    package = db.relationship("Package", back_populates="bookings")
    quotation = db.relationship("Quotation", back_populates="bookings", foreign_keys=[quotation_id])
    created_by = db.relationship("User")

    # one-to-one: the venue hold that reserves the hall for this booking
    venue_hold = db.relationship("VenueHold", back_populates="booking", uselist=False, cascade="all, delete-orphan")
    # child records owned by the booking are deleted with it
    schedules = db.relationship("EventSchedule", back_populates="booking", cascade="all, delete-orphan",
                                order_by="EventSchedule.start_time")
    services = db.relationship("EventService", back_populates="booking", cascade="all, delete-orphan")
    assignments = db.relationship("StaffAssignment", back_populates="booking", cascade="all, delete-orphan")
    catering_orders = db.relationship("CateringOrder", back_populates="booking", cascade="all, delete-orphan")
    decoration_designs = db.relationship("DecorationDesign", back_populates="booking", cascade="all, delete-orphan")
    # records that should survive (financial history) are only linked
    tasks = db.relationship("Task", back_populates="booking")
    invoices = db.relationship("Invoice", back_populates="booking")
    expenses = db.relationship("Expense", back_populates="booking")
    stock_movements = db.relationship("StockMovement", back_populates="booking")
    rental_orders = db.relationship("RentalOrder", back_populates="booking")
    transport_trips = db.relationship("TransportTrip", back_populates="booking")

    __table_args__ = (db.CheckConstraint("guest_count > 0", name="ck_booking_guests_positive"),)

    @property
    def services_total(self):
        return money(sum(s.total for s in self.services))

    def __str__(self):
        return f"{self.reference} · {self.title}"


class EventSchedule(db.Model):
    """One line of the event's run-sheet (e.g. 19:00 Baraat arrival)."""
    __tablename__ = "event_schedules"
    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey("event_bookings.id", ondelete="CASCADE"), nullable=False)
    activity = db.Column(db.String(150), nullable=False)
    start_time = db.Column(db.Time, nullable=False)
    end_time = db.Column(db.Time)
    responsible = db.Column(db.String(120))

    booking = db.relationship("EventBooking", back_populates="schedules")


class EventService(db.Model):
    """Association object: which services an event uses (M:N EventBooking <-> Service)."""
    __tablename__ = "event_services"
    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey("event_bookings.id", ondelete="CASCADE"), nullable=False)
    service_id = db.Column(db.Integer, db.ForeignKey("services.id"), nullable=False)
    quantity = db.Column(db.Integer, nullable=False, default=1)
    unit_price = db.Column(db.Float, nullable=False)
    notes = db.Column(db.String(255))

    booking = db.relationship("EventBooking", back_populates="services")
    service = db.relationship("Service", back_populates="event_services")

    __table_args__ = (
        db.UniqueConstraint("booking_id", "service_id", name="uq_event_service"),
        db.CheckConstraint("quantity > 0", name="ck_event_service_qty"),
    )

    @property
    def total(self):
        return money(self.quantity * self.unit_price)
