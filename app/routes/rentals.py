"""Rental orders: reserve -> dispatch (stock OUT) -> return (stock RETURN) -> close."""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.forms.inventory import RentalItemForm, RentalOrderForm
from app.models import InventoryItem, RentalOrder, RentalOrderItem
from app.models.base import next_reference
from app.utils import edit_record, fill_model, flash_form_errors, log_activity, paginate, safe_delete, save

bp = Blueprint("rentals", __name__, url_prefix="/rentals")

# status -> (next status, stock movement applied to every line, button label)
TRANSITIONS = {
    "Reserved": ("Dispatched", "OUT", "Dispatch items"),
    "Dispatched": ("Returned", "RETURN", "Mark returned"),
    "Returned": ("Closed", None, "Settle deposit & close"),
}


@bp.before_request
@login_required
def require_login():
    pass


@bp.route("/")
def index():
    status = request.args.get("status", "")
    stmt = db.select(RentalOrder).order_by(RentalOrder.start_date.desc())
    if status:
        stmt = stmt.where(RentalOrder.status == status)
    return render_template("rentals/index.html", pagination=paginate(stmt), status=status,
                           statuses=RentalOrder.STATUSES)


@bp.route("/create", methods=["GET", "POST"])
def create():
    form = RentalOrderForm()
    if form.validate_on_submit():
        order = fill_model(RentalOrder(reference=next_reference(RentalOrder, "RO-")), form)
        save(order, "created", f"Rental order {order.reference} created")
        flash("Rental order created. Add the items being rented.", "success")
        return redirect(url_for("rentals.detail", id=order.id))
    return render_template("shared/form.html", form=form, title="New Rental Order", cancel_url=url_for("rentals.index"))


@bp.route("/<int:id>")
def detail(id):
    order = db.get_or_404(RentalOrder, id)
    return render_template("rentals/detail.html", order=order, item_form=RentalItemForm(),
                           transition=TRANSITIONS.get(order.status))


@bp.route("/<int:id>/edit", methods=["GET", "POST"])
def edit(id):
    order = db.get_or_404(RentalOrder, id)
    form = RentalOrderForm(obj=order)
    if form.validate_on_submit():
        fill_model(order, form)
        save(order, "updated", f"Rental order {order.reference} updated")
        flash("Rental order updated.", "success")
        return redirect(url_for("rentals.detail", id=id))
    return render_template("shared/form.html", form=form, title=f"Edit {order.reference}",
                           cancel_url=url_for("rentals.detail", id=id))


@bp.route("/<int:id>/delete", methods=["POST"])
def delete(id):
    order = db.get_or_404(RentalOrder, id)
    if order.status == "Dispatched":
        flash("Items are still out with the customer. Mark them returned first.", "danger")
        return redirect(url_for("rentals.detail", id=id))
    safe_delete(order, f"Rental order {order.reference}")
    return redirect(url_for("rentals.index"))


@bp.route("/<int:id>/advance", methods=["POST"])
def advance(id):
    """Move the order to its next status and apply the matching stock movement."""
    order = db.get_or_404(RentalOrder, id)
    if order.status not in TRANSITIONS or not order.items:
        flash("Add at least one item before dispatching." if not order.items else "This order is already closed.",
              "warning")
        return redirect(url_for("rentals.detail", id=id))
    next_status, movement_type, _label = TRANSITIONS[order.status]
    try:
        if movement_type:
            for line in order.items:
                db.session.add(line.item.record_movement(movement_type, line.quantity, reference=order.reference,
                                                         booking_id=order.booking_id, user_id=current_user.id))
    except ValueError as error:
        db.session.rollback()
        flash(str(error), "danger")
        return redirect(url_for("rentals.detail", id=id))
    order.status = next_status
    log_activity("updated", order, f"Rental order {order.reference} → {next_status}")
    db.session.commit()
    flash(f"Rental order is now {next_status}.", "success")
    return redirect(url_for("rentals.detail", id=id))


@bp.route("/<int:id>/items", methods=["POST"])
def add_item(id):
    order = db.get_or_404(RentalOrder, id)
    form = RentalItemForm()
    if order.status != "Reserved":
        flash("Items can only be changed while the order is Reserved.", "warning")
    elif form.validate_on_submit():
        if any(line.item_id == form.item_id.data for line in order.items):
            flash("That item is already on the order.", "warning")
        else:
            item = db.session.get(InventoryItem, form.item_id.data)
            line = fill_model(RentalOrderItem(rental_order=order, daily_rate=item.rental_rate), form)
            save(line, "created", f"{item.name} added to {order.reference}")
            flash("Item added.", "success")
    else:
        flash_form_errors(form)
    return redirect(url_for("rentals.detail", id=id))


@bp.route("/<int:id>/items/<int:line_id>/delete", methods=["POST"])
def delete_item(id, line_id):
    line = db.get_or_404(RentalOrderItem, line_id)
    if line.rental_order_id != id:
        abort(404)
    if line.rental_order.status != "Reserved":
        flash("Items can only be changed while the order is Reserved.", "warning")
    else:
        safe_delete(line, f"{line.item.name} line")
    return redirect(url_for("rentals.detail", id=id))


@bp.route("/<int:id>/items/<int:line_id>/edit", methods=["GET", "POST"])
def edit_item(id, line_id):
    line = db.get_or_404(RentalOrderItem, line_id)
    if line.rental_order_id != id:
        abort(404)
    if line.rental_order.status != "Reserved":
        flash("Items can only be changed while the order is Reserved.", "warning")
        return redirect(url_for("rentals.detail", id=id))

    def use_item_rate():
        line.daily_rate = db.session.get(InventoryItem, line.item_id).rental_rate
    return edit_record(line, RentalItemForm(obj=line), "Rental line", url_for("rentals.detail", id=id),
                       check=use_item_rate)
