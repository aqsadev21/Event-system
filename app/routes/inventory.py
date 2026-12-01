"""Inventory items CRUD and stock movements."""
from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.forms.inventory import InventoryItemForm, OpeningStockForm, StockMovementForm
from app.models import InventoryCategory, InventoryItem, StockMovement
from app.utils import fill_model, flash_form_errors, log_activity, paginate, safe_delete, save

bp = Blueprint("inventory", __name__, url_prefix="/inventory")


@bp.before_request
@login_required
def require_login():
    pass


@bp.route("/")
def index():
    q = request.args.get("q", "").strip()
    category_id = request.args.get("category_id", type=int)
    stock = request.args.get("stock", "")
    stmt = db.select(InventoryItem).order_by(InventoryItem.name)
    if q:
        stmt = stmt.where(db.or_(InventoryItem.name.ilike(f"%{q}%"), InventoryItem.sku.ilike(f"%{q}%")))
    if category_id:
        stmt = stmt.where(InventoryItem.category_id == category_id)
    if stock == "low":
        stmt = stmt.where(InventoryItem.quantity_on_hand <= InventoryItem.reorder_level)
    elif stock == "in":
        stmt = stmt.where(InventoryItem.quantity_on_hand > InventoryItem.reorder_level)
    category_options = [(c.id, c.name) for c in
                        db.session.scalars(db.select(InventoryCategory).order_by(InventoryCategory.name))]
    return render_template("inventory/index.html", pagination=paginate(stmt), q=q, category_id=category_id,
                           stock=stock, category_options=category_options)


@bp.route("/create", methods=["GET", "POST"])
def create():
    form = OpeningStockForm()
    if form.validate_on_submit():
        item = fill_model(InventoryItem(quantity_on_hand=0), form)
        if form.opening_stock.data:
            db.session.add(item.record_movement("IN", form.opening_stock.data, reference="Opening stock",
                                                user_id=current_user.id))
        save(item, "created", f"Inventory item {item.sku} created")
        flash("Item added.", "success")
        return redirect(url_for("inventory.detail", id=item.id))
    return render_template("shared/form.html", form=form, title="Add Inventory Item",
                           cancel_url=url_for("inventory.index"))


@bp.route("/<int:id>")
def detail(id):
    item = db.get_or_404(InventoryItem, id)
    form = StockMovementForm(item_id=item.id)
    return render_template("inventory/detail.html", item=item, movement_form=form)


@bp.route("/<int:id>/edit", methods=["GET", "POST"])
def edit(id):
    item = db.get_or_404(InventoryItem, id)
    form = InventoryItemForm(obj=item)
    if form.validate_on_submit():
        fill_model(item, form)
        save(item, "updated", f"Inventory item {item.sku} updated")
        flash("Item updated. Use a stock movement to change the quantity.", "success")
        return redirect(url_for("inventory.detail", id=id))
    return render_template("shared/form.html", form=form, title=f"Edit {item.name}",
                           subtitle="Quantity on hand changes only through stock movements.",
                           cancel_url=url_for("inventory.detail", id=id))


@bp.route("/<int:id>/delete", methods=["POST"])
def delete(id):
    item = db.get_or_404(InventoryItem, id)
    if item.rental_lines or item.purchase_order_items or item.purchase_requests:
        flash("This item is used by rentals or purchasing records and cannot be deleted.", "danger")
        return redirect(url_for("inventory.detail", id=id))
    safe_delete(item, f"Item {item.name}")
    return redirect(url_for("inventory.index"))


# ---------------------------------------------------------------- stock movements
@bp.route("/movements")
def movements():
    movement_type = request.args.get("type", "")
    stmt = db.select(StockMovement).order_by(StockMovement.created_at.desc())
    if movement_type:
        stmt = stmt.where(StockMovement.movement_type == movement_type)
    return render_template("inventory/movements.html", pagination=paginate(stmt), movement_type=movement_type,
                           types=StockMovement.TYPES, form=StockMovementForm())


@bp.route("/movements/create", methods=["POST"])
def create_movement():
    form = StockMovementForm()
    if form.validate_on_submit():
        item = db.session.get(InventoryItem, form.item_id.data)
        try:
            movement = item.record_movement(form.movement_type.data, form.quantity.data,
                                            booking_id=form.booking_id.data or None,
                                            reference=form.reference.data or None, user_id=current_user.id)
        except ValueError as error:
            flash(str(error), "danger")
        else:
            db.session.add(movement)
            log_activity("created", "StockMovement", f"{movement.movement_type} {movement.quantity} × {item.name}")
            db.session.commit()
            flash(f"Stock updated: {item.name} now {item.quantity_on_hand} {item.unit}.", "success")
            return redirect(back_url())
    flash_form_errors(form)
    return redirect(back_url())


def back_url():
    """Return to the page the movement form was posted from (local paths only)."""
    target = request.form.get("next", "")
    return target if target.startswith("/") and not target.startswith("//") else url_for("inventory.movements")
