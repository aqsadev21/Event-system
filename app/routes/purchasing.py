"""Procure-to-pay: purchase requests -> purchase orders (+items) -> goods receipt -> supplier bill."""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.forms.inventory import (GoodsReceiptForm, PurchaseOrderForm, PurchaseOrderItemForm,
                                 PurchaseRequestForm, SupplierBillForm)
from app.models import GoodsReceipt, PurchaseOrder, PurchaseOrderItem, PurchaseRequest, SupplierBill
from app.models.base import next_reference
from app.utils import edit_record, fill_model, flash_form_errors, log_activity, paginate, safe_delete, save

bp = Blueprint("purchasing", __name__, url_prefix="/purchasing")
EDITABLE_PO = ("Draft", "Ordered")


@bp.before_request
@login_required
def require_login():
    pass


# ================================================================ purchase requests
@bp.route("/requests")
def requests():
    status = request.args.get("status", "")
    stmt = db.select(PurchaseRequest).order_by(PurchaseRequest.created_at.desc())
    if status:
        stmt = stmt.where(PurchaseRequest.status == status)
    return render_template("purchasing/requests.html", pagination=paginate(stmt), status=status,
                           statuses=PurchaseRequest.STATUSES)


@bp.route("/requests/create", methods=["GET", "POST"])
def request_create():
    form = PurchaseRequestForm(item_id=request.args.get("item_id", 0, type=int))
    if form.validate_on_submit():
        purchase_request = fill_model(PurchaseRequest(reference=next_reference(PurchaseRequest, "PR-"),
                                                      requested_by_id=current_user.id), form)
        save(purchase_request, "created", f"Purchase request {purchase_request.reference} raised")
        flash(f"Purchase request {purchase_request.reference} raised.", "success")
        return redirect(url_for("purchasing.requests"))
    return render_template("shared/form.html", form=form, title="New Purchase Request",
                           cancel_url=url_for("purchasing.requests"))


@bp.route("/requests/<int:id>/edit", methods=["GET", "POST"])
def request_edit(id):
    purchase_request = db.get_or_404(PurchaseRequest, id)
    form = PurchaseRequestForm(obj=purchase_request)
    if form.validate_on_submit():
        fill_model(purchase_request, form)
        save(purchase_request, "updated", f"Purchase request {purchase_request.reference} updated")
        flash("Purchase request updated.", "success")
        return redirect(url_for("purchasing.requests"))
    return render_template("shared/form.html", form=form, title=f"Edit {purchase_request.reference}",
                           cancel_url=url_for("purchasing.requests"))


@bp.route("/requests/<int:id>/delete", methods=["POST"])
def request_delete(id):
    purchase_request = db.get_or_404(PurchaseRequest, id)
    safe_delete(purchase_request, f"Purchase request {purchase_request.reference}")
    return redirect(url_for("purchasing.requests"))


# ================================================================ purchase orders
@bp.route("/orders")
def orders():
    status = request.args.get("status", "")
    stmt = db.select(PurchaseOrder).order_by(PurchaseOrder.order_date.desc())
    if status:
        stmt = stmt.where(PurchaseOrder.status == status)
    return render_template("purchasing/orders.html", pagination=paginate(stmt), status=status,
                           statuses=PurchaseOrder.STATUSES)


@bp.route("/orders/create", methods=["GET", "POST"])
def order_create():
    form = PurchaseOrderForm(purchase_request_id=request.args.get("request_id", 0, type=int))
    if form.validate_on_submit():
        order = fill_model(PurchaseOrder(reference=next_reference(PurchaseOrder, "PO-")), form)
        pr = order.purchase_request_id and db.session.get(PurchaseRequest, order.purchase_request_id)
        if pr:      # copy the requested item onto the order and mark the request as ordered
            order.items.append(PurchaseOrderItem(item_id=pr.item_id, quantity=pr.quantity, unit_cost=pr.item.unit_cost))
            pr.status = "Ordered"
        save(order, "created", f"Purchase order {order.reference} created")
        flash(f"Purchase order {order.reference} created.", "success")
        return redirect(url_for("purchasing.order_detail", id=order.id))
    return render_template("shared/form.html", form=form, title="New Purchase Order",
                           cancel_url=url_for("purchasing.orders"))


@bp.route("/orders/<int:id>")
def order_detail(id):
    order = db.get_or_404(PurchaseOrder, id)
    return render_template("purchasing/order_detail.html", order=order, item_form=PurchaseOrderItemForm(),
                           receipt_form=GoodsReceiptForm(), bill_form=SupplierBillForm(amount=order.total or None))


@bp.route("/orders/<int:id>/edit", methods=["GET", "POST"])
def order_edit(id):
    order = db.get_or_404(PurchaseOrder, id)
    form = PurchaseOrderForm(obj=order)
    if form.validate_on_submit():
        fill_model(order, form)
        save(order, "updated", f"Purchase order {order.reference} updated")
        flash("Purchase order updated.", "success")
        return redirect(url_for("purchasing.order_detail", id=id))
    return render_template("shared/form.html", form=form, title=f"Edit {order.reference}",
                           cancel_url=url_for("purchasing.order_detail", id=id))


@bp.route("/orders/<int:id>/delete", methods=["POST"])
def order_delete(id):
    order = db.get_or_404(PurchaseOrder, id)
    if order.status == "Received" or order.bills:
        flash("Received or billed orders cannot be deleted.", "danger")
        return redirect(url_for("purchasing.order_detail", id=id))
    safe_delete(order, f"Purchase order {order.reference}")
    return redirect(url_for("purchasing.orders"))


@bp.route("/orders/<int:id>/items", methods=["POST"])
def order_add_item(id):
    order = db.get_or_404(PurchaseOrder, id)
    form = PurchaseOrderItemForm()
    if order.status not in EDITABLE_PO:
        flash("Items can only be changed on Draft or Ordered purchase orders.", "warning")
    elif form.validate_on_submit():
        if any(line.item_id == form.item_id.data for line in order.items):
            flash("That item is already on the order.", "warning")
        else:
            save(fill_model(PurchaseOrderItem(purchase_order=order), form), "created", f"Line added to {order.reference}")
            flash("Item added.", "success")
    else:
        flash_form_errors(form)
    return redirect(url_for("purchasing.order_detail", id=id))


@bp.route("/orders/<int:id>/items/<int:line_id>/delete", methods=["POST"])
def order_delete_item(id, line_id):
    line = db.get_or_404(PurchaseOrderItem, line_id)
    if line.purchase_order_id != id:
        abort(404)
    if line.purchase_order.status not in EDITABLE_PO:
        flash("Items can only be changed on Draft or Ordered purchase orders.", "warning")
    else:
        safe_delete(line, f"{line.item.name} line")
    return redirect(url_for("purchasing.order_detail", id=id))


@bp.route("/orders/<int:id>/receive", methods=["POST"])
def order_receive(id):
    """Goods receipt: every line is added to stock with an IN movement."""
    order = db.get_or_404(PurchaseOrder, id)
    form = GoodsReceiptForm()
    if order.status != "Ordered" or not order.items:
        flash("Only an Ordered purchase order with items can be received.", "warning")
    elif form.validate_on_submit():
        receipt = fill_model(GoodsReceipt(purchase_order=order, received_by_id=current_user.id), form)
        db.session.add(receipt)
        for line in order.items:
            db.session.add(line.item.record_movement("IN", line.quantity, reference=f"GRN {order.reference}",
                                                     user_id=current_user.id))
        order.status = "Received"
        log_activity("created", "GoodsReceipt", f"Goods received for {order.reference}", order.id)
        db.session.commit()
        flash("Goods received — stock levels updated.", "success")
    else:
        flash_form_errors(form)
    return redirect(url_for("purchasing.order_detail", id=id))


# ================================================================ supplier bills
@bp.route("/orders/<int:id>/bills", methods=["POST"])
def order_add_bill(id):
    order = db.get_or_404(PurchaseOrder, id)
    form = SupplierBillForm(purchase_order=order)
    if order.status != "Received":
        flash("Record the goods receipt before entering the supplier bill.", "warning")
    elif form.validate_on_submit():
        bill = fill_model(SupplierBill(purchase_order=order, vendor_id=order.vendor_id), form)
        save(bill, "created", f"Supplier bill {bill.bill_number} recorded for {order.reference}")
        flash("Supplier bill recorded.", "success")
    else:
        flash_form_errors(form)
    return redirect(url_for("purchasing.order_detail", id=id))


@bp.route("/bills/<int:bill_id>/toggle-paid", methods=["POST"])
def bill_toggle_paid(bill_id):
    bill = db.get_or_404(SupplierBill, bill_id)
    bill.status = "Unpaid" if bill.status == "Paid" else "Paid"
    save(bill, "updated", f"Supplier bill {bill.bill_number} marked {bill.status}")
    flash(f"Bill {bill.bill_number} marked {bill.status}.", "success")
    return redirect(url_for("purchasing.order_detail", id=bill.purchase_order_id) if bill.purchase_order_id
                    else url_for("vendors.detail", id=bill.vendor_id))


@bp.route("/bills/<int:bill_id>/delete", methods=["POST"])
def bill_delete(bill_id):
    bill = db.get_or_404(SupplierBill, bill_id)
    order_id = bill.purchase_order_id
    safe_delete(bill, f"Supplier bill {bill.bill_number}")
    return redirect(url_for("purchasing.order_detail", id=order_id) if order_id else url_for("purchasing.orders"))


@bp.route("/orders/<int:id>/items/<int:line_id>/edit", methods=["GET", "POST"])
def order_edit_item(id, line_id):
    line = db.get_or_404(PurchaseOrderItem, line_id)
    if line.purchase_order_id != id:
        abort(404)
    if line.purchase_order.status not in EDITABLE_PO:
        flash("Items can only be changed on Draft or Ordered purchase orders.", "warning")
        return redirect(url_for("purchasing.order_detail", id=id))
    return edit_record(line, PurchaseOrderItemForm(obj=line), "Order line", url_for("purchasing.order_detail", id=id))


@bp.route("/bills/<int:bill_id>/edit", methods=["GET", "POST"])
def bill_edit(bill_id):
    bill = db.get_or_404(SupplierBill, bill_id)
    back = (url_for("purchasing.order_detail", id=bill.purchase_order_id) if bill.purchase_order_id
            else url_for("vendors.detail", id=bill.vendor_id))
    return edit_record(bill, SupplierBillForm(obj=bill), f"Bill {bill.bill_number}", back)
