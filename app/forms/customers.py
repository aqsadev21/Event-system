from wtforms import DateField, EmailField, FloatField, IntegerField, SelectField, StringField, TextAreaField
from wtforms.validators import DataRequired, Email, InputRequired, Length, NumberRange, Optional, ValidationError

from app.forms.common import PHONE, BaseForm, ExistsIn, Unique, choices, lower_strip, static_choices, strip
from app.models import Branch, Customer, EventType, FollowUp, Inquiry


class CustomerForm(BaseForm):
    name = StringField("Full name", filters=[strip], validators=[DataRequired(), Length(min=3, max=120)])
    email = EmailField("Email", filters=[lower_strip], validators=[
        DataRequired(), Email(message="Enter a valid email address."),
        Unique(Customer, "email", "A customer with this email already exists.")])
    phone = StringField("Phone", filters=[strip], validators=[DataRequired(), PHONE])
    city = StringField("City", filters=[strip], validators=[DataRequired(), Length(max=60)])
    branch_id = SelectField("Branch", coerce=int, validators=[ExistsIn(Branch, optional=True)])
    status = SelectField("Status", choices=static_choices(Customer.STATUSES))
    address = StringField("Address", filters=[strip], validators=[Optional(), Length(max=255)])
    notes = TextAreaField("Notes", validators=[Optional(), Length(max=2000)])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.branch_id.choices = choices(Branch, order_by=Branch.name, blank="— No branch —")


class ContactForm(BaseForm):
    name = StringField("Contact name", filters=[strip], validators=[DataRequired(), Length(max=120)])
    relation = StringField("Relation", filters=[strip], validators=[DataRequired(), Length(max=60)])
    phone = StringField("Phone", filters=[strip], validators=[DataRequired(), PHONE])
    email = EmailField("Email", filters=[lower_strip], validators=[Optional(), Email()])


class InquiryForm(BaseForm):
    customer_id = SelectField("Customer", coerce=int,
                              validators=[DataRequired("Please select a customer."), ExistsIn(Customer)])
    event_type_id = SelectField("Event type", coerce=int,
                                validators=[DataRequired("Please select an event type."), ExistsIn(EventType)])
    event_date = DateField("Preferred event date", validators=[Optional()])
    guest_count = IntegerField("Expected guests", validators=[
        DataRequired("Enter the number of guests."), NumberRange(min=1, max=5000)])
    budget = FloatField("Budget (PKR)", validators=[InputRequired(), NumberRange(min=0)])
    source = SelectField("Source", choices=static_choices(Inquiry.SOURCES))
    status = SelectField("Status", choices=static_choices(Inquiry.STATUSES))
    notes = TextAreaField("Requirements / notes", validators=[Optional(), Length(max=2000)])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.customer_id.choices = choices(Customer, order_by=Customer.name)
        self.event_type_id.choices = choices(EventType, order_by=EventType.name)


class FollowUpForm(BaseForm):
    follow_up_date = DateField("Date", validators=[DataRequired()])
    method = SelectField("Method", choices=static_choices(FollowUp.METHODS))
    outcome = StringField("Outcome", filters=[strip], validators=[DataRequired(), Length(max=255)])
    next_action_date = DateField("Next action date", validators=[Optional()])

    def validate_next_action_date(self, field):
        if field.data and self.follow_up_date.data and field.data < self.follow_up_date.data:
            raise ValidationError("Next action date cannot be before the follow-up date.")
