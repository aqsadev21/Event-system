"""Quotations, packages, services and menus."""
from datetime import date

from wtforms import BooleanField, DateField, FloatField, IntegerField, SelectField, StringField, TextAreaField
from wtforms.validators import DataRequired, InputRequired, Length, NumberRange, Optional, ValidationError

from app.extensions import db
from app.forms.common import BaseForm, ExistsIn, Unique, choices, static_choices, strip
from app.models import (Customer, EventType, Inquiry, Menu, MenuItem, Package, Quotation, Service)


class QuotationForm(BaseForm):
    customer_id = SelectField("Customer", coerce=int,
                              validators=[DataRequired("Please select a customer."), ExistsIn(Customer)])
    inquiry_id = SelectField("Inquiry", coerce=int, validators=[ExistsIn(Inquiry, optional=True)])
    event_type_id = SelectField("Event type", coerce=int, validators=[ExistsIn(EventType, optional=True)])
    package_id = SelectField("Package (adds its services as items)", coerce=int,
                             validators=[ExistsIn(Package, optional=True)])
    event_date = DateField("Event date", validators=[Optional()])
    guest_count = IntegerField("Guests", validators=[DataRequired(), NumberRange(min=1, max=10000)])
    valid_until = DateField("Valid until", validators=[DataRequired()])
    discount = FloatField("Discount (PKR)", default=0, validators=[InputRequired(), NumberRange(min=0)])
    tax_rate = FloatField("Tax rate (%)", default=0, validators=[InputRequired(), NumberRange(min=0, max=100)])
    status = SelectField("Status", choices=static_choices(Quotation.STATUSES))
    notes = TextAreaField("Notes", validators=[Optional(), Length(max=2000)])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.customer_id.choices = choices(Customer, order_by=Customer.name)
        self.inquiry_id.choices = choices(
            Inquiry, lambda i: f"#{i.id} · {i.customer.name} · {i.event_type.name}", blank="— None —")
        self.event_type_id.choices = choices(EventType, order_by=EventType.name, blank="— None —")
        self.package_id.choices = choices(Package, order_by=Package.name, blank="— None —")

    def validate_valid_until(self, field):
        if self.instance is None and field.data and field.data < date.today():
            raise ValidationError("Validity date cannot be in the past.")

    def validate_inquiry_id(self, field):
        """Relationship rule: the linked inquiry must belong to the selected customer."""
        if field.data:
            inquiry = db.session.get(Inquiry, field.data)
            if inquiry and inquiry.customer_id != self.customer_id.data:
                raise ValidationError("This inquiry belongs to a different customer.")


class LineItemForm(BaseForm):
    """Used for both quotation items and invoice items."""
    description = StringField("Description", filters=[strip], validators=[DataRequired(), Length(max=200)])
    quantity = IntegerField("Qty", default=1, validators=[DataRequired(), NumberRange(min=1, max=100000)])
    unit_price = FloatField("Unit price (PKR)", validators=[InputRequired(), NumberRange(min=0)])


class ServiceForm(BaseForm):
    name = StringField("Service name", filters=[strip], validators=[
        DataRequired(), Length(max=100), Unique(Service, "name", "A service with this name already exists.")])
    category = SelectField("Category", choices=static_choices(Service.CATEGORIES))
    unit_price = FloatField("Unit price (PKR)", validators=[InputRequired(), NumberRange(min=0)])
    unit = SelectField("Charged", choices=static_choices(["per event", "per guest", "per hour", "per item"]))
    is_active = BooleanField("Active", default=True)
    description = TextAreaField("Description", validators=[Optional(), Length(max=2000)])


class PackageForm(BaseForm):
    name = StringField("Package name", filters=[strip], validators=[
        DataRequired(), Length(max=100), Unique(Package, "name", "A package with this name already exists.")])
    event_type_id = SelectField("Event type", coerce=int, validators=[ExistsIn(EventType, optional=True)])
    price = FloatField("Package price (PKR)", validators=[InputRequired(), NumberRange(min=0)])
    max_guests = IntegerField("Maximum guests", validators=[DataRequired(), NumberRange(min=1, max=10000)])
    is_active = BooleanField("Active", default=True)
    description = TextAreaField("Description", validators=[Optional(), Length(max=2000)])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.event_type_id.choices = choices(EventType, order_by=EventType.name, blank="— Any —")


class PackageItemForm(BaseForm):
    service_id = SelectField("Service", coerce=int, validators=[DataRequired("Select a service."), ExistsIn(Service)])
    quantity = IntegerField("Quantity", default=1, validators=[DataRequired(), NumberRange(min=1, max=10000)])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.service_id.choices = choices(Service, order_by=Service.name)


class MenuForm(BaseForm):
    name = StringField("Menu name", filters=[strip], validators=[
        DataRequired(), Length(max=100), Unique(Menu, "name", "A menu with this name already exists.")])
    cuisine = StringField("Cuisine", filters=[strip], validators=[DataRequired(), Length(max=60)])
    price_per_head = FloatField("Price per head (PKR)", validators=[DataRequired(), NumberRange(min=1)])
    is_active = BooleanField("Active", default=True)
    description = TextAreaField("Description", validators=[Optional(), Length(max=2000)])


class MenuItemForm(BaseForm):
    name = StringField("Dish", filters=[strip], validators=[DataRequired(), Length(max=100)])
    course = SelectField("Course", choices=static_choices(MenuItem.COURSES))
    is_vegetarian = BooleanField("Vegetarian")
