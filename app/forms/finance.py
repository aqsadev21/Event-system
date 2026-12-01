from datetime import date

from wtforms import BooleanField, DateField, FloatField, SelectField, StringField, TextAreaField
from wtforms.validators import DataRequired, InputRequired, Length, NumberRange, Optional, ValidationError

from app.extensions import db
from app.forms.common import BaseForm, ExistsIn, choices, static_choices, strip
from app.forms.inventory import booking_choices
from app.models import Branch, CashClosing, Customer, EventBooking, Expense, Payment, Vendor


class InvoiceForm(BaseForm):
    customer_id = SelectField("Customer", coerce=int,
                              validators=[DataRequired("Select a customer."), ExistsIn(Customer)])
    booking_id = SelectField("Event", coerce=int, validators=[ExistsIn(EventBooking, optional=True)])
    issue_date = DateField("Issue date", default=date.today, validators=[DataRequired()])
    due_date = DateField("Due date", validators=[DataRequired()])
    discount = FloatField("Discount (PKR)", default=0, validators=[InputRequired(), NumberRange(min=0)])
    tax_rate = FloatField("Tax rate (%)", default=0, validators=[InputRequired(), NumberRange(min=0, max=100)])
    notes = TextAreaField("Notes", validators=[Optional(), Length(max=2000)])
    copy_services = BooleanField("Copy the event's venue, services and catering as invoice items", default=True)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.customer_id.choices = choices(Customer, order_by=Customer.name)
        self.booking_id.choices = booking_choices()
        if self.instance is not None:          # only offered when creating
            del self.copy_services

    def validate_due_date(self, field):
        if self.issue_date.data and field.data and field.data < self.issue_date.data:
            raise ValidationError("Due date cannot be before the issue date.")

    def validate_booking_id(self, field):
        if field.data:
            booking = db.session.get(EventBooking, field.data)
            if booking and booking.customer_id != self.customer_id.data:
                raise ValidationError("This event belongs to a different customer.")


class PaymentForm(BaseForm):
    amount = FloatField("Amount (PKR)", validators=[DataRequired("Enter an amount."), NumberRange(min=1)])
    method = SelectField("Method", choices=static_choices(Payment.METHODS))
    paid_on = DateField("Paid on", default=date.today, validators=[DataRequired()])
    reference = StringField("Reference", filters=[strip], validators=[Optional(), Length(max=60)])

    def __init__(self, *args, invoice=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.invoice = invoice

    def validate_amount(self, field):
        """A payment can never exceed what is still owed."""
        if self.invoice is None or not field.data:
            return
        # when editing, this payment's current amount is already counted as paid
        allowed = self.invoice.balance + (self.instance.amount if self.instance is not None else 0)
        if field.data > allowed + 0.001:
            raise ValidationError(f"Amount exceeds the outstanding balance of PKR {allowed:,.2f}.")

    def validate_paid_on(self, field):
        if field.data and field.data > date.today():
            raise ValidationError("Payment date cannot be in the future.")


class ExpenseForm(BaseForm):
    category = SelectField("Category", choices=static_choices(Expense.CATEGORIES))
    description = StringField("Description", filters=[strip], validators=[DataRequired(), Length(max=200)])
    amount = FloatField("Amount (PKR)", validators=[DataRequired("Enter an amount."), NumberRange(min=1)])
    expense_date = DateField("Date", default=date.today, validators=[DataRequired()])
    status = SelectField("Status", choices=static_choices(Expense.STATUSES))
    vendor_id = SelectField("Vendor", coerce=int, validators=[ExistsIn(Vendor, optional=True)])
    booking_id = SelectField("Event", coerce=int, validators=[ExistsIn(EventBooking, optional=True)])
    branch_id = SelectField("Branch", coerce=int, validators=[ExistsIn(Branch, optional=True)])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.vendor_id.choices = choices(Vendor, order_by=Vendor.name, blank="— None —")
        self.booking_id.choices = booking_choices()
        self.branch_id.choices = choices(Branch, order_by=Branch.name, blank="— None —")


class CashClosingForm(BaseForm):
    branch_id = SelectField("Branch", coerce=int, validators=[DataRequired("Select a branch."), ExistsIn(Branch)])
    closing_date = DateField("Closing date", default=date.today, validators=[DataRequired()])
    opening_balance = FloatField("Opening balance (PKR)", default=0, validators=[InputRequired(), NumberRange(min=0)])
    counted_amount = FloatField("Cash counted in drawer (PKR)", validators=[InputRequired(), NumberRange(min=0)])
    notes = StringField("Notes", filters=[strip], validators=[Optional(), Length(max=255)])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.branch_id.choices = choices(Branch, order_by=Branch.name)

    def validate_closing_date(self, field):
        if field.data and field.data > date.today():
            raise ValidationError("You cannot close a future day.")
        existing = field.data and self.branch_id.data and db.session.scalar(db.select(CashClosing).where(
            CashClosing.branch_id == self.branch_id.data, CashClosing.closing_date == field.data))
        if existing and (self.instance is None or existing.id != self.instance.id):
            raise ValidationError("This branch has already been closed for that day.")
