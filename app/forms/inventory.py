"""Vendors, purchasing, inventory and rentals."""
from datetime import date

from wtforms import BooleanField, DateField, EmailField, FloatField, IntegerField, SelectField, StringField, TextAreaField
from wtforms.validators import DataRequired, Email, InputRequired, Length, NumberRange, Optional, ValidationError

from app.extensions import db
from app.forms.common import (PHONE, BaseForm, ExistsIn, Unique, choices, lower_strip, static_choices, strip)
from app.models import (Customer, EventBooking, InventoryCategory, InventoryItem, PurchaseOrder,
                        PurchaseRequest, RentalOrder, Service, StockMovement, SupplierBill, Vendor)


def item_choices(blank="— Select —", rentable_only=False):
    where = InventoryItem.is_rentable.is_(True) if rentable_only else None
    return choices(InventoryItem, lambda i: f"{i.name} ({i.sku}) — {i.quantity_on_hand} {i.unit} in stock",
                   order_by=InventoryItem.name, blank=blank, where=where)


def booking_choices(blank="— None —"):
    return choices(EventBooking, str, order_by=EventBooking.event_date.desc(), blank=blank)


# ------------------------------------------------------------------ vendors
class VendorForm(BaseForm):
    name = StringField("Company name", filters=[strip], validators=[
        DataRequired(), Length(max=120), Unique(Vendor, "name", "A vendor with this name already exists.")])
    contact_person = StringField("Contact person", filters=[strip], validators=[DataRequired(), Length(max=120)])
    phone = StringField("Phone", filters=[strip], validators=[DataRequired(), PHONE])
    email = EmailField("Email", filters=[lower_strip], validators=[
        Optional(), Email(), Unique(Vendor, "email", "A vendor with this email already exists.")])
    city = StringField("City", filters=[strip], validators=[DataRequired(), Length(max=60)])
    address = StringField("Address", filters=[strip], validators=[Optional(), Length(max=255)])
    is_active = BooleanField("Active", default=True)


class VendorServiceForm(BaseForm):
    service_id = SelectField("Service", coerce=int, validators=[DataRequired("Select a service."), ExistsIn(Service)])
    rate = FloatField("Vendor rate (PKR)", validators=[InputRequired(), NumberRange(min=0)])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.service_id.choices = choices(Service, order_by=Service.name)


# ------------------------------------------------------------------ inventory
class InventoryItemForm(BaseForm):
    sku = StringField("SKU", filters=[lambda v: v.strip().upper() if v else v], validators=[
        DataRequired(), Length(max=30), Unique(InventoryItem, "sku", "This SKU is already used.")])
    name = StringField("Item name", filters=[strip], validators=[DataRequired(), Length(max=120)])
    category_id = SelectField("Category", coerce=int,
                              validators=[DataRequired("Select a category."), ExistsIn(InventoryCategory)])
    unit = SelectField("Unit", choices=static_choices(["pcs", "sets", "kg", "litres", "metres", "boxes"]))
    reorder_level = IntegerField("Reorder level", default=0, validators=[InputRequired(), NumberRange(min=0)])
    unit_cost = FloatField("Unit cost (PKR)", default=0, validators=[InputRequired(), NumberRange(min=0)])
    is_rentable = BooleanField("Available for rent")
    rental_rate = FloatField("Rental rate per day (PKR)", default=0, validators=[InputRequired(), NumberRange(min=0)])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.category_id.choices = choices(InventoryCategory, order_by=InventoryCategory.name)


class OpeningStockForm(InventoryItemForm):
    """Create form only: the opening quantity is posted as the first stock movement."""
    opening_stock = IntegerField("Opening stock", default=0, validators=[InputRequired(), NumberRange(min=0)])


class StockMovementForm(BaseForm):
    item_id = SelectField("Item", coerce=int, validators=[DataRequired("Select an item."), ExistsIn(InventoryItem)])
    movement_type = SelectField("Movement", choices=[
        ("IN", "IN — stock received"), ("OUT", "OUT — issued to event"),
        ("RETURN", "RETURN — back from event"), ("DAMAGE", "DAMAGE — broken / lost")])
    quantity = IntegerField("Quantity", validators=[DataRequired(), NumberRange(min=1, max=100000)])
    booking_id = SelectField("Event (optional)", coerce=int, validators=[ExistsIn(EventBooking, optional=True)])
    reference = StringField("Reference / note", filters=[strip], validators=[Optional(), Length(max=120)])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.item_id.choices = item_choices()
        self.booking_id.choices = booking_choices()

    def validate_quantity(self, field):
        """Stock can never go below zero."""
        if self.movement_type.data in StockMovement.INCREASING or not self.item_id.data or not field.data:
            return
        item = db.session.get(InventoryItem, self.item_id.data)
        if item and field.data > item.quantity_on_hand:
            raise ValidationError(f"Only {item.quantity_on_hand} {item.unit} of {item.name} in stock.")


class RentalOrderForm(BaseForm):
    customer_id = SelectField("Customer", coerce=int,
                              validators=[DataRequired("Select a customer."), ExistsIn(Customer)])
    booking_id = SelectField("Event (optional)", coerce=int, validators=[ExistsIn(EventBooking, optional=True)])
    start_date = DateField("Start date", validators=[DataRequired()])
    end_date = DateField("End date", validators=[DataRequired()])
    deposit = FloatField("Security deposit (PKR)", default=0, validators=[InputRequired(), NumberRange(min=0)])
    notes = TextAreaField("Notes", validators=[Optional(), Length(max=1000)])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.customer_id.choices = choices(Customer, order_by=Customer.name)
        self.booking_id.choices = booking_choices()

    def validate_end_date(self, field):
        if self.start_date.data and field.data and field.data < self.start_date.data:
            raise ValidationError("End date cannot be before the start date.")


class RentalItemForm(BaseForm):
    item_id = SelectField("Item", coerce=int, validators=[DataRequired("Select an item."), ExistsIn(InventoryItem)])
    quantity = IntegerField("Quantity", validators=[DataRequired(), NumberRange(min=1, max=100000)])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.item_id.choices = item_choices(rentable_only=True)

    def validate_quantity(self, field):
        item = db.session.get(InventoryItem, self.item_id.data) if self.item_id.data else None
        if item and field.data and field.data > item.quantity_on_hand:
            raise ValidationError(f"Only {item.quantity_on_hand} {item.unit} available.")


# ------------------------------------------------------------------ purchasing
class PurchaseRequestForm(BaseForm):
    item_id = SelectField("Item", coerce=int, validators=[DataRequired("Select an item."), ExistsIn(InventoryItem)])
    quantity = IntegerField("Quantity", validators=[DataRequired(), NumberRange(min=1, max=100000)])
    reason = StringField("Reason", filters=[strip], validators=[DataRequired(), Length(max=255)])
    status = SelectField("Status", choices=static_choices(PurchaseRequest.STATUSES))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.item_id.choices = item_choices()


class PurchaseOrderForm(BaseForm):
    vendor_id = SelectField("Vendor", coerce=int, validators=[DataRequired("Select a vendor."), ExistsIn(Vendor)])
    purchase_request_id = SelectField("From purchase request", coerce=int,
                                      validators=[ExistsIn(PurchaseRequest, optional=True)])
    order_date = DateField("Order date", default=date.today, validators=[DataRequired()])
    expected_date = DateField("Expected delivery", validators=[Optional()])
    status = SelectField("Status", choices=static_choices(["Draft", "Ordered", "Cancelled"]))
    notes = TextAreaField("Notes", validators=[Optional(), Length(max=1000)])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.vendor_id.choices = choices(Vendor, order_by=Vendor.name, where=Vendor.is_active.is_(True))
        self.purchase_request_id.choices = choices(
            PurchaseRequest, lambda r: f"{r.reference} · {r.item.name} × {r.quantity} ({r.status})", blank="— None —")
        if self.instance is not None and self.instance.status == "Received":
            self.status.choices = [("Received", "Received")]

    def validate_expected_date(self, field):
        if field.data and self.order_date.data and field.data < self.order_date.data:
            raise ValidationError("Expected date cannot be before the order date.")


class PurchaseOrderItemForm(BaseForm):
    item_id = SelectField("Item", coerce=int, validators=[DataRequired("Select an item."), ExistsIn(InventoryItem)])
    quantity = IntegerField("Quantity", validators=[DataRequired(), NumberRange(min=1, max=100000)])
    unit_cost = FloatField("Unit cost (PKR)", validators=[InputRequired(), NumberRange(min=0)])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.item_id.choices = item_choices()


class GoodsReceiptForm(BaseForm):
    received_date = DateField("Received on", default=date.today, validators=[DataRequired()])
    notes = StringField("Notes", filters=[strip], validators=[Optional(), Length(max=255)])


class SupplierBillForm(BaseForm):
    bill_number = StringField("Bill number", filters=[strip], validators=[DataRequired(), Length(max=40)])
    bill_date = DateField("Bill date", default=date.today, validators=[DataRequired()])
    due_date = DateField("Due date", validators=[DataRequired()])
    amount = FloatField("Amount (PKR)", validators=[DataRequired(), NumberRange(min=1)])
    status = SelectField("Status", choices=static_choices(SupplierBill.STATUSES))

    def __init__(self, *args, purchase_order=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.purchase_order = purchase_order

    def validate_due_date(self, field):
        if self.bill_date.data and field.data and field.data < self.bill_date.data:
            raise ValidationError("Due date cannot be before the bill date.")

    def validate_bill_number(self, field):
        if self.purchase_order is not None:
            vendor_id = self.purchase_order.vendor_id
        else:
            vendor_id = self.instance.vendor_id if self.instance is not None else None
        exists = db.session.scalar(db.select(SupplierBill).where(
            SupplierBill.vendor_id == vendor_id, SupplierBill.bill_number == field.data))
        if exists and (self.instance is None or exists.id != self.instance.id):
            raise ValidationError("This vendor bill number has already been recorded.")
