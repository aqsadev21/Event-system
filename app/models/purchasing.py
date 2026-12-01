"""Vendors and the procure-to-pay chain:
PurchaseRequest -> PurchaseOrder (+items) -> GoodsReceipt -> SupplierBill."""
from app.extensions import db
from app.models.base import TimestampMixin, money, local_now


class Vendor(TimestampMixin, db.Model):
    __tablename__ = "vendors"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), unique=True, nullable=False)
    contact_person = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(30), nullable=False)
    email = db.Column(db.String(120), unique=True)
    city = db.Column(db.String(60), nullable=False)
    address = db.Column(db.String(255))
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    services = db.relationship("VendorService", back_populates="vendor", cascade="all, delete-orphan")
    purchase_orders = db.relationship("PurchaseOrder", back_populates="vendor")
    supplier_bills = db.relationship("SupplierBill", back_populates="vendor")
    expenses = db.relationship("Expense", back_populates="vendor")
    decoration_designs = db.relationship("DecorationDesign", back_populates="vendor")

    @property
    def outstanding(self):
        return money(sum(b.amount for b in self.supplier_bills if b.status == "Unpaid"))

    def __str__(self):
        return self.name


class VendorService(db.Model):
    """Association object: services a vendor supplies, with their rate (M:N Vendor <-> Service)."""
    __tablename__ = "vendor_services"
    id = db.Column(db.Integer, primary_key=True)
    vendor_id = db.Column(db.Integer, db.ForeignKey("vendors.id", ondelete="CASCADE"), nullable=False)
    service_id = db.Column(db.Integer, db.ForeignKey("services.id"), nullable=False)
    rate = db.Column(db.Float, nullable=False)

    vendor = db.relationship("Vendor", back_populates="services")
    service = db.relationship("Service", back_populates="vendor_services")

    __table_args__ = (db.UniqueConstraint("vendor_id", "service_id", name="uq_vendor_service"),)


class PurchaseRequest(TimestampMixin, db.Model):
    __tablename__ = "purchase_requests"
    STATUSES = ["Pending", "Approved", "Rejected", "Ordered"]

    id = db.Column(db.Integer, primary_key=True)
    reference = db.Column(db.String(20), unique=True, nullable=False)
    item_id = db.Column(db.Integer, db.ForeignKey("inventory_items.id"), nullable=False)
    requested_by_id = db.Column(db.Integer, db.ForeignKey("users.id"))
    quantity = db.Column(db.Integer, nullable=False)
    reason = db.Column(db.String(255), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="Pending")

    item = db.relationship("InventoryItem", back_populates="purchase_requests")
    requested_by = db.relationship("User")
    purchase_orders = db.relationship("PurchaseOrder", back_populates="purchase_request")

    __table_args__ = (db.CheckConstraint("quantity > 0", name="ck_pr_qty"),)


class PurchaseOrder(TimestampMixin, db.Model):
    __tablename__ = "purchase_orders"
    STATUSES = ["Draft", "Ordered", "Received", "Cancelled"]

    id = db.Column(db.Integer, primary_key=True)
    reference = db.Column(db.String(20), unique=True, nullable=False)
    vendor_id = db.Column(db.Integer, db.ForeignKey("vendors.id"), nullable=False)
    purchase_request_id = db.Column(db.Integer, db.ForeignKey("purchase_requests.id", ondelete="SET NULL"))
    order_date = db.Column(db.Date, nullable=False)
    expected_date = db.Column(db.Date)
    status = db.Column(db.String(20), nullable=False, default="Draft")
    notes = db.Column(db.Text)

    vendor = db.relationship("Vendor", back_populates="purchase_orders")
    purchase_request = db.relationship("PurchaseRequest", back_populates="purchase_orders")
    items = db.relationship("PurchaseOrderItem", back_populates="purchase_order", cascade="all, delete-orphan")
    receipts = db.relationship("GoodsReceipt", back_populates="purchase_order", cascade="all, delete-orphan")
    bills = db.relationship("SupplierBill", back_populates="purchase_order")

    @property
    def total(self):
        return money(sum(i.total for i in self.items))


class PurchaseOrderItem(db.Model):
    __tablename__ = "purchase_order_items"
    id = db.Column(db.Integer, primary_key=True)
    purchase_order_id = db.Column(db.Integer, db.ForeignKey("purchase_orders.id", ondelete="CASCADE"), nullable=False)
    item_id = db.Column(db.Integer, db.ForeignKey("inventory_items.id"), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    unit_cost = db.Column(db.Float, nullable=False)

    purchase_order = db.relationship("PurchaseOrder", back_populates="items")
    item = db.relationship("InventoryItem", back_populates="purchase_order_items")

    __table_args__ = (
        db.UniqueConstraint("purchase_order_id", "item_id", name="uq_po_item"),
        db.CheckConstraint("quantity > 0", name="ck_po_item_qty"),
    )

    @property
    def total(self):
        return money(self.quantity * self.unit_cost)


class GoodsReceipt(db.Model):
    """Recording a receipt adds every PO line to stock (see purchasing routes)."""
    __tablename__ = "goods_receipts"
    id = db.Column(db.Integer, primary_key=True)
    purchase_order_id = db.Column(db.Integer, db.ForeignKey("purchase_orders.id", ondelete="CASCADE"), nullable=False)
    received_by_id = db.Column(db.Integer, db.ForeignKey("users.id"))
    received_date = db.Column(db.Date, nullable=False)
    notes = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, nullable=False, default=local_now)

    purchase_order = db.relationship("PurchaseOrder", back_populates="receipts")
    received_by = db.relationship("User")


class SupplierBill(TimestampMixin, db.Model):
    __tablename__ = "supplier_bills"
    STATUSES = ["Unpaid", "Paid"]

    id = db.Column(db.Integer, primary_key=True)
    vendor_id = db.Column(db.Integer, db.ForeignKey("vendors.id"), nullable=False)
    purchase_order_id = db.Column(db.Integer, db.ForeignKey("purchase_orders.id", ondelete="SET NULL"))
    bill_number = db.Column(db.String(40), nullable=False)
    bill_date = db.Column(db.Date, nullable=False)
    due_date = db.Column(db.Date, nullable=False)
    amount = db.Column(db.Float, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="Unpaid")

    vendor = db.relationship("Vendor", back_populates="supplier_bills")
    purchase_order = db.relationship("PurchaseOrder", back_populates="bills")

    __table_args__ = (
        db.UniqueConstraint("vendor_id", "bill_number", name="uq_vendor_bill_number"),
        db.CheckConstraint("amount > 0", name="ck_bill_amount"),
    )
