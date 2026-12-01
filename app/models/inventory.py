"""Inventory items, stock movements and rental orders."""
from app.extensions import db
from app.models.base import TimestampMixin, money, local_now


class InventoryCategory(db.Model):
    __tablename__ = "inventory_categories"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(60), unique=True, nullable=False)
    description = db.Column(db.String(255))

    items = db.relationship("InventoryItem", back_populates="category")

    def __str__(self):
        return self.name


class InventoryItem(TimestampMixin, db.Model):
    __tablename__ = "inventory_items"
    id = db.Column(db.Integer, primary_key=True)
    sku = db.Column(db.String(30), unique=True, nullable=False)
    name = db.Column(db.String(120), nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey("inventory_categories.id"), nullable=False)
    unit = db.Column(db.String(20), nullable=False, default="pcs")
    quantity_on_hand = db.Column(db.Integer, nullable=False, default=0)
    reorder_level = db.Column(db.Integer, nullable=False, default=0)
    unit_cost = db.Column(db.Float, nullable=False, default=0)
    is_rentable = db.Column(db.Boolean, nullable=False, default=False)
    rental_rate = db.Column(db.Float, nullable=False, default=0)   # per day

    category = db.relationship("InventoryCategory", back_populates="items")
    movements = db.relationship("StockMovement", back_populates="item", cascade="all, delete-orphan",
                                order_by="StockMovement.created_at.desc()")
    rental_lines = db.relationship("RentalOrderItem", back_populates="item")
    purchase_requests = db.relationship("PurchaseRequest", back_populates="item")
    purchase_order_items = db.relationship("PurchaseOrderItem", back_populates="item")

    __table_args__ = (
        db.CheckConstraint("quantity_on_hand >= 0", name="ck_item_stock_not_negative"),
        db.CheckConstraint("reorder_level >= 0", name="ck_item_reorder"),
    )

    def record_movement(self, movement_type, quantity, **details):
        """The ONLY way stock changes: adds a StockMovement and updates quantity_on_hand."""
        movement = StockMovement(item=self, movement_type=movement_type, quantity=quantity, **details)
        new_quantity = self.quantity_on_hand + movement.signed_quantity
        if new_quantity < 0:
            raise ValueError(f"Not enough stock of {self.name}: {self.quantity_on_hand} {self.unit} available.")
        self.quantity_on_hand = new_quantity
        return movement

    @property
    def is_low_stock(self):
        return self.quantity_on_hand <= self.reorder_level

    @property
    def stock_value(self):
        return money(self.quantity_on_hand * self.unit_cost)

    def __str__(self):
        return f"{self.name} ({self.sku})"


class StockMovement(db.Model):
    """Every change to stock is recorded here — quantity_on_hand is never edited directly."""
    __tablename__ = "stock_movements"
    TYPES = ["IN", "OUT", "RETURN", "DAMAGE"]
    INCREASING = {"IN", "RETURN"}

    id = db.Column(db.Integer, primary_key=True)
    item_id = db.Column(db.Integer, db.ForeignKey("inventory_items.id", ondelete="CASCADE"), nullable=False)
    booking_id = db.Column(db.Integer, db.ForeignKey("event_bookings.id", ondelete="SET NULL"))
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"))
    movement_type = db.Column(db.String(10), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    reference = db.Column(db.String(120))
    created_at = db.Column(db.DateTime, nullable=False, default=local_now)

    item = db.relationship("InventoryItem", back_populates="movements")
    booking = db.relationship("EventBooking", back_populates="stock_movements")
    user = db.relationship("User")

    __table_args__ = (db.CheckConstraint("quantity > 0", name="ck_movement_qty"),)

    @property
    def signed_quantity(self):
        return self.quantity if self.movement_type in self.INCREASING else -self.quantity


class RentalOrder(TimestampMixin, db.Model):
    __tablename__ = "rental_orders"
    STATUSES = ["Reserved", "Dispatched", "Returned", "Closed"]

    id = db.Column(db.Integer, primary_key=True)
    reference = db.Column(db.String(20), unique=True, nullable=False)
    customer_id = db.Column(db.Integer, db.ForeignKey("customers.id"), nullable=False)
    booking_id = db.Column(db.Integer, db.ForeignKey("event_bookings.id", ondelete="SET NULL"))
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    deposit = db.Column(db.Float, nullable=False, default=0)
    status = db.Column(db.String(20), nullable=False, default="Reserved")
    notes = db.Column(db.Text)

    customer = db.relationship("Customer", back_populates="rental_orders")
    booking = db.relationship("EventBooking", back_populates="rental_orders")
    items = db.relationship("RentalOrderItem", back_populates="rental_order", cascade="all, delete-orphan")

    __table_args__ = (db.CheckConstraint("end_date >= start_date", name="ck_rental_dates"),)

    @property
    def days(self):
        return (self.end_date - self.start_date).days + 1

    @property
    def total(self):
        return money(sum(line.quantity * line.daily_rate for line in self.items) * self.days)


class RentalOrderItem(db.Model):
    """Association object: inventory items in a rental order (M:N RentalOrder <-> InventoryItem)."""
    __tablename__ = "rental_order_items"
    id = db.Column(db.Integer, primary_key=True)
    rental_order_id = db.Column(db.Integer, db.ForeignKey("rental_orders.id", ondelete="CASCADE"), nullable=False)
    item_id = db.Column(db.Integer, db.ForeignKey("inventory_items.id"), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    daily_rate = db.Column(db.Float, nullable=False)

    rental_order = db.relationship("RentalOrder", back_populates="items")
    item = db.relationship("InventoryItem", back_populates="rental_lines")

    __table_args__ = (
        db.UniqueConstraint("rental_order_id", "item_id", name="uq_rental_item"),
        db.CheckConstraint("quantity > 0", name="ck_rental_item_qty"),
    )
