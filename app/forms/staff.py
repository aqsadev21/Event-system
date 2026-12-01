from datetime import date

from wtforms import DateField, EmailField, FloatField, SelectField, StringField, TextAreaField
from wtforms.validators import DataRequired, Email, InputRequired, Length, NumberRange, Optional, ValidationError

from app.extensions import db
from app.forms.common import PHONE, BaseForm, ExistsIn, Unique, choices, lower_strip, static_choices, strip
from app.forms.inventory import booking_choices
from app.models import Branch, EventBooking, Staff, Task, TransportTrip, User


class StaffForm(BaseForm):
    name = StringField("Full name", filters=[strip], validators=[DataRequired(), Length(min=3, max=120)])
    designation = StringField("Designation", filters=[strip], validators=[DataRequired(), Length(max=60)])
    phone = StringField("Phone", filters=[strip], validators=[DataRequired(), PHONE])
    email = EmailField("Email", filters=[lower_strip], validators=[
        Optional(), Email(), Unique(Staff, "email", "A staff member with this email already exists.")])
    daily_wage = FloatField("Daily wage (PKR)", validators=[InputRequired(), NumberRange(min=0)])
    joined_on = DateField("Joined on", default=date.today, validators=[DataRequired()])
    status = SelectField("Status", choices=static_choices(Staff.STATUSES))
    branch_id = SelectField("Branch", coerce=int, validators=[ExistsIn(Branch, optional=True)])
    user_id = SelectField("Login account", coerce=int, validators=[ExistsIn(User, optional=True)])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.branch_id.choices = choices(Branch, order_by=Branch.name, blank="— No branch —")
        self.user_id.choices = choices(User, lambda u: f"{u.name} ({u.email})", order_by=User.name, blank="— None —")

    def validate_joined_on(self, field):
        if field.data and field.data > date.today():
            raise ValidationError("Joining date cannot be in the future.")

    def validate_user_id(self, field):
        if field.data:
            linked = db.session.scalar(db.select(Staff).where(Staff.user_id == field.data))
            if linked and (self.instance is None or linked.id != self.instance.id):
                raise ValidationError(f"This login is already linked to {linked.name}.")


class TaskForm(BaseForm):
    title = StringField("Task", filters=[strip], validators=[DataRequired(), Length(min=3, max=150)])
    booking_id = SelectField("Event", coerce=int, validators=[ExistsIn(EventBooking, optional=True)])
    assigned_to_id = SelectField("Assigned to", coerce=int, validators=[ExistsIn(Staff, optional=True)])
    due_date = DateField("Due date", validators=[DataRequired()])
    priority = SelectField("Priority", choices=static_choices(Task.PRIORITIES), default="Medium")
    status = SelectField("Status", choices=static_choices(Task.STATUSES))
    description = TextAreaField("Description", validators=[Optional(), Length(max=2000)])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.booking_id.choices = booking_choices()
        self.assigned_to_id.choices = choices(Staff, str, order_by=Staff.name, blank="— Unassigned —")


class TripForm(BaseForm):
    booking_id = SelectField("Event", coerce=int, validators=[ExistsIn(EventBooking, optional=True)])
    driver_id = SelectField("Driver", coerce=int, validators=[ExistsIn(Staff, optional=True)])
    vehicle = StringField("Vehicle", filters=[strip], validators=[DataRequired(), Length(max=60)])
    origin = StringField("From", filters=[strip], validators=[DataRequired(), Length(max=120)])
    destination = StringField("To", filters=[strip], validators=[DataRequired(), Length(max=120)])
    trip_date = DateField("Trip date", validators=[DataRequired()])
    status = SelectField("Status", choices=static_choices(TransportTrip.STATUSES))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.booking_id.choices = booking_choices()
        self.driver_id.choices = choices(Staff, str, order_by=Staff.name, blank="— Unassigned —")
