"""Venues (halls) and the time windows they are held/blocked for."""
from app.extensions import db
from app.models.base import TimestampMixin, local_now


class Venue(TimestampMixin, db.Model):
    __tablename__ = "venues"
    STATUSES = ["Available", "Maintenance"]

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    branch_id = db.Column(db.Integer, db.ForeignKey("branches.id"))
    location = db.Column(db.String(255), nullable=False)
    capacity = db.Column(db.Integer, nullable=False)
    base_price = db.Column(db.Float, nullable=False)
    has_ac = db.Column(db.Boolean, nullable=False, default=True)
    has_parking = db.Column(db.Boolean, nullable=False, default=True)
    status = db.Column(db.String(20), nullable=False, default="Available")
    description = db.Column(db.Text)

    branch = db.relationship("Branch", back_populates="venues")
    bookings = db.relationship("EventBooking", back_populates="venue")
    holds = db.relationship("VenueHold", back_populates="venue", cascade="all, delete-orphan",
                            order_by="VenueHold.start_at")

    __table_args__ = (
        db.CheckConstraint("capacity > 0", name="ck_venue_capacity_positive"),
        db.CheckConstraint("base_price >= 0", name="ck_venue_price_positive"),
    )

    def __str__(self):
        return self.name


class VenueHold(db.Model):
    """A block of time a venue is unavailable (an event booking, setup or maintenance)."""
    __tablename__ = "venue_holds"
    REASONS = ["Booking", "Setup", "Maintenance"]

    id = db.Column(db.Integer, primary_key=True)
    venue_id = db.Column(db.Integer, db.ForeignKey("venues.id", ondelete="CASCADE"), nullable=False)
    booking_id = db.Column(db.Integer, db.ForeignKey("event_bookings.id", ondelete="CASCADE"))
    start_at = db.Column(db.DateTime, nullable=False)
    end_at = db.Column(db.DateTime, nullable=False)
    reason = db.Column(db.String(20), nullable=False, default="Booking")
    created_at = db.Column(db.DateTime, nullable=False, default=local_now)

    venue = db.relationship("Venue", back_populates="holds")
    booking = db.relationship("EventBooking", back_populates="venue_hold")

    __table_args__ = (db.CheckConstraint("end_at > start_at", name="ck_hold_window_valid"),)
