"""Event booking forms. BookingForm holds the main business-rule validation."""
from datetime import date, datetime

from wtforms import DateField, FloatField, IntegerField, SelectField, StringField, TextAreaField, TimeField
from wtforms.validators import DataRequired, InputRequired, Length, NumberRange, Optional, ValidationError

from app.extensions import db
from app.forms.common import BaseForm, ExistsIn, choices, static_choices, strip
from app.models import (CateringOrder, Customer, DecorationDesign, EventBooking, EventType, Menu,
                        Package, Service, Staff, StaffAssignment, Vendor, Venue, VenueHold)


def times_overlap(start_a, end_a, start_b, end_b):
    return start_a < end_b and start_b < end_a


class BookingForm(BaseForm):
    title = StringField("Event title", filters=[strip], validators=[DataRequired(), Length(min=3, max=150)])
    customer_id = SelectField("Customer", coerce=int,
                              validators=[DataRequired("Please select a customer."), ExistsIn(Customer)])
    event_type_id = SelectField("Event type", coerce=int,
                                validators=[DataRequired("Please select an event type."), ExistsIn(EventType)])
    venue_id = SelectField("Venue", coerce=int,
                           validators=[DataRequired("Please select a venue."), ExistsIn(Venue)])
    package_id = SelectField("Package", coerce=int, validators=[ExistsIn(Package, optional=True)])
    event_date = DateField("Event date", validators=[DataRequired("Enter a valid date.")])
    start_time = TimeField("Start time", validators=[DataRequired("Enter a start time.")])
    end_time = TimeField("End time", validators=[DataRequired("Enter an end time.")])
    guest_count = IntegerField("Guest count", validators=[
        DataRequired("Enter the number of guests."), NumberRange(min=1, max=10000)])
    status = SelectField("Status", choices=static_choices(EventBooking.STATUSES))
    notes = TextAreaField("Notes", validators=[Optional(), Length(max=2000)])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.customer_id.choices = choices(Customer, order_by=Customer.name)
        self.event_type_id.choices = choices(EventType, order_by=EventType.name)
        self.venue_id.choices = choices(Venue, lambda v: f"{v.name} (capacity {v.capacity})", order_by=Venue.name)
        self.package_id.choices = choices(Package, order_by=Package.name, blank="— No package —")

    # --- single-field rules ------------------------------------------------
    def validate_event_date(self, field):
        date_changed = self.instance is None or self.instance.event_date != field.data
        if field.data and date_changed and field.data < date.today():
            raise ValidationError("Event date cannot be in the past.")

    def validate_end_time(self, field):
        if self.start_time.data and field.data and field.data <= self.start_time.data:
            raise ValidationError("End time must be after the start time.")

    # --- cross-field / database rules ---------------------------------------
    def validate(self, extra_validators=None):
        if not super().validate(extra_validators):
            return False
        venue = db.session.get(Venue, self.venue_id.data)
        ok = True
        if venue.status == "Maintenance":
            self.venue_id.errors.append(f"{venue.name} is under maintenance.")
            ok = False
        if self.guest_count.data > venue.capacity:
            self.guest_count.errors.append(f"{venue.name} holds at most {venue.capacity} guests.")
            ok = False
        if self.status.data != "Cancelled" and self._venue_clash(venue):
            self.venue_id.errors.append(f"{venue.name} is already booked at that time on {self.event_date.data:%d %b %Y}.")
            ok = False
        return ok

    def _venue_clash(self, venue):
        """True if another active booking or a maintenance hold overlaps this time slot."""
        current_id = self.instance.id if self.instance else None
        start = datetime.combine(self.event_date.data, self.start_time.data)
        end = datetime.combine(self.event_date.data, self.end_time.data)
        for hold in db.session.scalars(db.select(VenueHold).where(VenueHold.venue_id == venue.id)):
            if hold.booking_id is not None and hold.booking_id == current_id:
                continue
            if hold.booking is not None and hold.booking.status == "Cancelled":
                continue
            if times_overlap(start, end, hold.start_at, hold.end_at):
                return True
        return False


class BookingStatusForm(BaseForm):
    status = SelectField("Status", choices=static_choices(EventBooking.STATUSES))


class ScheduleForm(BaseForm):
    activity = StringField("Activity", filters=[strip], validators=[DataRequired(), Length(max=150)])
    start_time = TimeField("Start", validators=[DataRequired()])
    end_time = TimeField("End", validators=[Optional()])
    responsible = StringField("Responsible", filters=[strip], validators=[Optional(), Length(max=120)])

    def validate_end_time(self, field):
        if field.data and self.start_time.data and field.data <= self.start_time.data:
            raise ValidationError("End time must be after the start time.")


class EventServiceForm(BaseForm):
    service_id = SelectField("Service", coerce=int, validators=[DataRequired("Select a service."), ExistsIn(Service)])
    quantity = IntegerField("Quantity", default=1, validators=[DataRequired(), NumberRange(min=1, max=10000)])
    unit_price = FloatField("Unit price (blank = list price)", validators=[Optional(), NumberRange(min=0)])
    notes = StringField("Notes", filters=[strip], validators=[Optional(), Length(max=255)])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.service_id.choices = choices(Service, lambda s: f"{s.name} — PKR {s.unit_price:,.0f} {s.unit}",
                                          order_by=Service.name, where=Service.is_active.is_(True))


class AssignmentForm(BaseForm):
    staff_id = SelectField("Staff member", coerce=int, validators=[DataRequired("Select a staff member."), ExistsIn(Staff)])
    duty = StringField("Duty", filters=[strip], validators=[DataRequired(), Length(max=80)])
    shift_start = TimeField("Shift start", validators=[DataRequired()])
    shift_end = TimeField("Shift end", validators=[DataRequired()])

    def __init__(self, *args, booking=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.booking = booking
        self.staff_id.choices = choices(Staff, str, order_by=Staff.name, where=Staff.status == "Active")

    def validate_shift_end(self, field):
        if self.shift_start.data and field.data and field.data <= self.shift_start.data:
            raise ValidationError("Shift end must be after shift start.")

    def validate_staff_id(self, field):
        """A staff member cannot work two events whose shifts overlap on the same day."""
        if not (self.booking and field.data and self.shift_start.data and self.shift_end.data):
            return
        stmt = (db.select(StaffAssignment).join(EventBooking)
                .where(StaffAssignment.staff_id == field.data,
                       EventBooking.event_date == self.booking.event_date,
                       EventBooking.status != "Cancelled"))
        for other in db.session.scalars(stmt):
            if self.instance is not None and other.id == self.instance.id:
                continue                                    # editing: ignore the assignment itself
            if other.booking_id == self.booking.id:
                raise ValidationError("This staff member is already assigned to this event.")
            if times_overlap(self.shift_start.data, self.shift_end.data, other.shift_start, other.shift_end):
                raise ValidationError(f"Shift clashes with {other.booking.reference} on the same day.")


class CateringOrderForm(BaseForm):
    menu_id = SelectField("Menu", coerce=int, validators=[DataRequired("Select a menu."), ExistsIn(Menu)])
    guest_count = IntegerField("Guests", validators=[DataRequired(), NumberRange(min=1, max=10000)])
    price_per_head = FloatField("Price per head (blank = menu price)", validators=[Optional(), NumberRange(min=1)])
    status = SelectField("Status", choices=static_choices(CateringOrder.STATUSES))
    notes = TextAreaField("Notes", validators=[Optional(), Length(max=1000)])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.menu_id.choices = choices(Menu, lambda m: f"{m.name} — PKR {m.price_per_head:,.0f}/head",
                                       order_by=Menu.name, where=Menu.is_active.is_(True))


class DecorationForm(BaseForm):
    theme = StringField("Theme", filters=[strip], validators=[DataRequired(), Length(max=120)])
    color_scheme = StringField("Colour scheme", filters=[strip], validators=[Optional(), Length(max=120)])
    budget = FloatField("Budget (PKR)", validators=[InputRequired(), NumberRange(min=0)])
    vendor_id = SelectField("Vendor", coerce=int, validators=[ExistsIn(Vendor, optional=True)])
    status = SelectField("Status", choices=static_choices(DecorationDesign.STATUSES))
    notes = TextAreaField("Notes", validators=[Optional(), Length(max=1000)])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.vendor_id.choices = choices(Vendor, order_by=Vendor.name, blank="— In-house —")
