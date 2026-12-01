"""Staff, their event assignments, tasks and transport trips."""
from app.extensions import db
from app.models.base import TimestampMixin


class Staff(TimestampMixin, db.Model):
    __tablename__ = "staff"
    STATUSES = ["Active", "Inactive"]

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), unique=True)
    phone = db.Column(db.String(30), nullable=False)
    designation = db.Column(db.String(60), nullable=False)
    daily_wage = db.Column(db.Float, nullable=False, default=0)
    joined_on = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="Active")
    branch_id = db.Column(db.Integer, db.ForeignKey("branches.id"))
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), unique=True)  # optional login

    branch = db.relationship("Branch", back_populates="staff")
    user = db.relationship("User", back_populates="staff_profile")
    assignments = db.relationship("StaffAssignment", back_populates="staff", cascade="all, delete-orphan")
    tasks = db.relationship("Task", back_populates="assignee")
    trips = db.relationship("TransportTrip", back_populates="driver")

    __table_args__ = (db.CheckConstraint("daily_wage >= 0", name="ck_staff_wage"),)

    def __str__(self):
        return f"{self.name} — {self.designation}"


class StaffAssignment(db.Model):
    """Association object: staff working an event (M:N Staff <-> EventBooking)."""
    __tablename__ = "staff_assignments"
    id = db.Column(db.Integer, primary_key=True)
    staff_id = db.Column(db.Integer, db.ForeignKey("staff.id", ondelete="CASCADE"), nullable=False)
    booking_id = db.Column(db.Integer, db.ForeignKey("event_bookings.id", ondelete="CASCADE"), nullable=False)
    duty = db.Column(db.String(80), nullable=False)
    shift_start = db.Column(db.Time, nullable=False)
    shift_end = db.Column(db.Time, nullable=False)

    staff = db.relationship("Staff", back_populates="assignments")
    booking = db.relationship("EventBooking", back_populates="assignments")

    __table_args__ = (db.UniqueConstraint("staff_id", "booking_id", name="uq_staff_booking"),)


class Task(TimestampMixin, db.Model):
    __tablename__ = "tasks"
    STATUSES = ["To Do", "In Progress", "Done"]
    PRIORITIES = ["Low", "Medium", "High"]

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text)
    booking_id = db.Column(db.Integer, db.ForeignKey("event_bookings.id", ondelete="SET NULL"))
    assigned_to_id = db.Column(db.Integer, db.ForeignKey("staff.id", ondelete="SET NULL"))
    due_date = db.Column(db.Date, nullable=False)
    priority = db.Column(db.String(10), nullable=False, default="Medium")
    status = db.Column(db.String(20), nullable=False, default="To Do")

    booking = db.relationship("EventBooking", back_populates="tasks")
    assignee = db.relationship("Staff", back_populates="tasks")


class TransportTrip(TimestampMixin, db.Model):
    __tablename__ = "transport_trips"
    STATUSES = ["Planned", "Dispatched", "Delivered", "Returned"]

    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey("event_bookings.id", ondelete="SET NULL"))
    driver_id = db.Column(db.Integer, db.ForeignKey("staff.id", ondelete="SET NULL"))
    vehicle = db.Column(db.String(60), nullable=False)
    origin = db.Column(db.String(120), nullable=False)
    destination = db.Column(db.String(120), nullable=False)
    trip_date = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="Planned")

    booking = db.relationship("EventBooking", back_populates="transport_trips")
    driver = db.relationship("Staff", back_populates="trips")
