from wtforms import BooleanField, DateTimeLocalField, FloatField, IntegerField, SelectField, StringField, TextAreaField
from wtforms.validators import DataRequired, InputRequired, Length, NumberRange, Optional, ValidationError

from app.forms.common import BaseForm, ExistsIn, Unique, choices, static_choices, strip
from app.models import Branch, Venue


class VenueForm(BaseForm):
    name = StringField("Venue name", filters=[strip], validators=[
        DataRequired(), Length(max=100), Unique(Venue, "name", "A venue with this name already exists.")])
    branch_id = SelectField("Branch", coerce=int, validators=[ExistsIn(Branch, optional=True)])
    location = StringField("Location", filters=[strip], validators=[DataRequired(), Length(max=255)])
    capacity = IntegerField("Capacity (guests)", validators=[DataRequired(), NumberRange(min=1, max=10000)])
    base_price = FloatField("Base price (PKR)", validators=[InputRequired(), NumberRange(min=0)])
    status = SelectField("Status", choices=static_choices(Venue.STATUSES))
    has_ac = BooleanField("Air conditioned")
    has_parking = BooleanField("Parking available")
    description = TextAreaField("Description", validators=[Optional(), Length(max=2000)])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.branch_id.choices = choices(Branch, order_by=Branch.name, blank="— No branch —")


class VenueHoldForm(BaseForm):
    """Block a venue for setup or maintenance."""
    start_at = DateTimeLocalField("From", format="%Y-%m-%dT%H:%M", validators=[DataRequired()])
    end_at = DateTimeLocalField("Until", format="%Y-%m-%dT%H:%M", validators=[DataRequired()])
    reason = SelectField("Reason", choices=static_choices(["Maintenance", "Setup"]))

    def validate_end_at(self, field):
        if self.start_at.data and field.data and field.data <= self.start_at.data:
            raise ValidationError("End must be after start.")
