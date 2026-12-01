"""Invoices, invoice lines, payments, expenses and daily cash closing."""
from app.extensions import db
from app.models.base import TimestampMixin, money, local_now


class Invoice(TimestampMixin, db.Model):
    __tablename__ = "invoices"
    STATUSES = ["Unpaid", "Partially Paid", "Paid", "Cancelled"]

    id = db.Column(db.Integer, primary_key=True)
    number = db.Column(db.String(20), unique=True, nullable=False)
    customer_id = db.Column(db.Integer, db.ForeignKey("customers.id"), nullable=False)
    booking_id = db.Column(db.Integer, db.ForeignKey("event_bookings.id", ondelete="SET NULL"))
    issue_date = db.Column(db.Date, nullable=False)
    due_date = db.Column(db.Date, nullable=False)
    discount = db.Column(db.Float, nullable=False, default=0)
    tax_rate = db.Column(db.Float, nullable=False, default=0)
    status = db.Column(db.String(20), nullable=False, default="Unpaid")
    notes = db.Column(db.Text)

    customer = db.relationship("Customer", back_populates="invoices")
    booking = db.relationship("EventBooking", back_populates="invoices")
    items = db.relationship("InvoiceItem", back_populates="invoice", cascade="all, delete-orphan")
    payments = db.relationship("Payment", back_populates="invoice", cascade="all, delete-orphan",
                               order_by="Payment.paid_on")

    __table_args__ = (
        db.CheckConstraint("due_date >= issue_date", name="ck_invoice_dates"),
        db.CheckConstraint("discount >= 0", name="ck_invoice_discount"),
    )

    # --- calculated values (never stored, so they can't get out of sync) ---
    @property
    def subtotal(self):
        return money(sum(item.total for item in self.items))

    @property
    def tax_amount(self):
        return money((self.subtotal - (self.discount or 0)) * (self.tax_rate or 0) / 100)

    @property
    def total(self):
        return money(self.subtotal - (self.discount or 0) + self.tax_amount)

    @property
    def amount_paid(self):
        return money(sum(p.amount for p in self.payments))

    @property
    def balance(self):
        return money(self.total - self.amount_paid)

    def refresh_status(self):
        """Derive the payment status from the payments recorded so far."""
        if self.status == "Cancelled":
            return
        if self.amount_paid <= 0:
            self.status = "Unpaid"
        elif self.balance > 0:
            self.status = "Partially Paid"
        else:
            self.status = "Paid"


class InvoiceItem(db.Model):
    __tablename__ = "invoice_items"
    id = db.Column(db.Integer, primary_key=True)
    invoice_id = db.Column(db.Integer, db.ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False)
    description = db.Column(db.String(200), nullable=False)
    quantity = db.Column(db.Integer, nullable=False, default=1)
    unit_price = db.Column(db.Float, nullable=False)

    invoice = db.relationship("Invoice", back_populates="items")

    __table_args__ = (db.CheckConstraint("quantity > 0", name="ck_invoice_item_qty"),)

    @property
    def total(self):
        return money(self.quantity * self.unit_price)


class Payment(db.Model):
    __tablename__ = "payments"
    METHODS = ["Cash", "Bank Transfer", "Card", "Cheque"]

    id = db.Column(db.Integer, primary_key=True)
    invoice_id = db.Column(db.Integer, db.ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False)
    received_by_id = db.Column(db.Integer, db.ForeignKey("users.id"))
    amount = db.Column(db.Float, nullable=False)
    method = db.Column(db.String(20), nullable=False)
    paid_on = db.Column(db.Date, nullable=False)
    reference = db.Column(db.String(60))
    created_at = db.Column(db.DateTime, nullable=False, default=local_now)

    invoice = db.relationship("Invoice", back_populates="payments")
    received_by = db.relationship("User")

    __table_args__ = (db.CheckConstraint("amount > 0", name="ck_payment_amount"),)


class Expense(TimestampMixin, db.Model):
    __tablename__ = "expenses"
    CATEGORIES = ["Venue", "Catering", "Decoration", "Transport", "Salaries", "Utilities", "Purchases", "Other"]
    STATUSES = ["Pending", "Approved", "Paid"]

    id = db.Column(db.Integer, primary_key=True)
    category = db.Column(db.String(30), nullable=False)
    description = db.Column(db.String(200), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    expense_date = db.Column(db.Date, nullable=False, index=True)
    status = db.Column(db.String(20), nullable=False, default="Pending")
    vendor_id = db.Column(db.Integer, db.ForeignKey("vendors.id", ondelete="SET NULL"))
    booking_id = db.Column(db.Integer, db.ForeignKey("event_bookings.id", ondelete="SET NULL"))
    branch_id = db.Column(db.Integer, db.ForeignKey("branches.id"))
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"))

    vendor = db.relationship("Vendor", back_populates="expenses")
    booking = db.relationship("EventBooking", back_populates="expenses")
    branch = db.relationship("Branch", back_populates="expenses")
    created_by = db.relationship("User")

    __table_args__ = (db.CheckConstraint("amount > 0", name="ck_expense_amount"),)


class CashClosing(db.Model):
    """End-of-day cash reconciliation for one branch."""
    __tablename__ = "cash_closings"
    id = db.Column(db.Integer, primary_key=True)
    branch_id = db.Column(db.Integer, db.ForeignKey("branches.id", ondelete="CASCADE"), nullable=False)
    closed_by_id = db.Column(db.Integer, db.ForeignKey("users.id"))
    closing_date = db.Column(db.Date, nullable=False)
    opening_balance = db.Column(db.Float, nullable=False, default=0)
    cash_in = db.Column(db.Float, nullable=False, default=0)       # cash payments received that day
    cash_out = db.Column(db.Float, nullable=False, default=0)      # expenses paid that day
    counted_amount = db.Column(db.Float, nullable=False)
    notes = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, nullable=False, default=local_now)

    branch = db.relationship("Branch", back_populates="cash_closings")
    closed_by = db.relationship("User")

    __table_args__ = (db.UniqueConstraint("branch_id", "closing_date", name="uq_branch_closing_day"),)

    @property
    def expected_amount(self):
        return money(self.opening_balance + self.cash_in - self.cash_out)

    @property
    def difference(self):
        return money(self.counted_amount - self.expected_amount)
