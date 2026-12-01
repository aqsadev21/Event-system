"""Invoices CRUD, invoice items, payments (balance calculation) and daily cash closing."""
from datetime import date, timedelta

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func

from app.extensions import db
from app.forms.finance import CashClosingForm, InvoiceForm, PaymentForm
from app.forms.sales import LineItemForm
from app.models import CashClosing, Customer, EventBooking, Expense, Invoice, InvoiceItem, Payment
from app.models.base import next_reference
from app.utils import edit_record, fill_model, flash_form_errors, paginate, safe_delete, save

bp = Blueprint("billing", __name__, url_prefix="/billing")


@bp.before_request
@login_required
def require_login():
    pass


def items_from_booking(booking):
    """Turn a booking's venue, services and catering into invoice lines."""
    lines = [InvoiceItem(description=f"Venue hire — {booking.venue.name}", quantity=1,
                         unit_price=booking.venue.base_price)]
    lines += [InvoiceItem(description=s.service.name, quantity=s.quantity, unit_price=s.unit_price)
              for s in booking.services]
    lines += [InvoiceItem(description=f"Catering — {c.menu.name} ({c.guest_count} guests)", quantity=c.guest_count,
                          unit_price=c.price_per_head) for c in booking.catering_orders]
    return lines


# ================================================================ invoices
@bp.route("/")
def index():
    status = request.args.get("status", "")
    q = request.args.get("q", "").strip()
    stmt = db.select(Invoice).join(Customer).order_by(Invoice.issue_date.desc(), Invoice.id.desc())
    if status:
        stmt = stmt.where(Invoice.status == status)
    if q:
        stmt = stmt.where(db.or_(Invoice.number.ilike(f"%{q}%"), Customer.name.ilike(f"%{q}%")))
    return render_template("billing/index.html", pagination=paginate(stmt), status=status, q=q,
                           statuses=Invoice.STATUSES)


@bp.route("/create", methods=["GET", "POST"])
def create():
    booking = db.session.get(EventBooking, request.args.get("booking_id", 0, type=int))
    form = InvoiceForm(due_date=date.today() + timedelta(days=7))
    if request.method == "GET" and booking:
        form.customer_id.data, form.booking_id.data = booking.customer_id, booking.id
    if form.validate_on_submit():
        invoice = fill_model(Invoice(number=next_reference(Invoice, "INV-")), form)
        linked = db.session.get(EventBooking, invoice.booking_id) if invoice.booking_id else None
        if linked and form.copy_services.data:
            invoice.items.extend(items_from_booking(linked))
        save(invoice, "created", f"Invoice {invoice.number} generated")
        flash(f"Invoice {invoice.number} generated.", "success")
        return redirect(url_for("billing.detail", id=invoice.id))
    return render_template("shared/form.html", form=form, title="Generate Invoice", cancel_url=url_for("billing.index"))


@bp.route("/<int:id>")
def detail(id):
    invoice = db.get_or_404(Invoice, id)
    return render_template("billing/detail.html", invoice=invoice, item_form=LineItemForm(),
                           payment_form=PaymentForm(amount=invoice.balance or None))


@bp.route("/<int:id>/edit", methods=["GET", "POST"])
def edit(id):
    invoice = db.get_or_404(Invoice, id)
    form = InvoiceForm(obj=invoice)
    if form.validate_on_submit():
        fill_model(invoice, form)
        invoice.refresh_status()
        save(invoice, "updated", f"Invoice {invoice.number} updated")
        flash("Invoice updated.", "success")
        return redirect(url_for("billing.detail", id=id))
    return render_template("shared/form.html", form=form, title=f"Edit {invoice.number}",
                           cancel_url=url_for("billing.detail", id=id))


@bp.route("/<int:id>/delete", methods=["POST"])
def delete(id):
    invoice = db.get_or_404(Invoice, id)
    if invoice.payments:
        flash("Invoices with recorded payments cannot be deleted. Remove the payments first.", "danger")
        return redirect(url_for("billing.detail", id=id))
    safe_delete(invoice, f"Invoice {invoice.number}")
    return redirect(url_for("billing.index"))


@bp.route("/<int:id>/items", methods=["POST"])
def add_item(id):
    invoice = db.get_or_404(Invoice, id)
    form = LineItemForm()
    if form.validate_on_submit():
        invoice.items.append(fill_model(InvoiceItem(), form))
        invoice.refresh_status()
        save(invoice, "updated", f"Item added to invoice {invoice.number}")
        flash("Item added — totals recalculated.", "success")
    else:
        flash_form_errors(form)
    return redirect(url_for("billing.detail", id=id))


@bp.route("/<int:id>/items/<int:item_id>/delete", methods=["POST"])
def delete_item(id, item_id):
    item = db.get_or_404(InvoiceItem, item_id)
    invoice = item.invoice
    if invoice.id != id:
        abort(404)
    if invoice.amount_paid > invoice.total - item.total:
        flash("Removing this item would make the invoice total less than the amount already paid.", "danger")
    else:
        invoice.items.remove(item)
        invoice.refresh_status()
        safe_delete(item, f"Item '{item.description}'")
    return redirect(url_for("billing.detail", id=id))


# ================================================================ payments
@bp.route("/<int:id>/payments", methods=["POST"])
def add_payment(id):
    invoice = db.get_or_404(Invoice, id)
    form = PaymentForm(invoice=invoice)
    if invoice.status == "Cancelled":
        flash("Cannot record a payment on a cancelled invoice.", "danger")
    elif form.validate_on_submit():
        payment = fill_model(Payment(received_by_id=current_user.id), form)
        invoice.payments.append(payment)
        invoice.refresh_status()
        save(payment, "created", f"Payment of PKR {payment.amount:,.0f} recorded on {invoice.number}")
        flash(f"Payment recorded. Remaining balance: PKR {invoice.balance:,.0f}.", "success")
    else:
        flash_form_errors(form)
    return redirect(url_for("billing.detail", id=id))


@bp.route("/<int:id>/payments/<int:payment_id>/delete", methods=["POST"])
def delete_payment(id, payment_id):
    payment = db.get_or_404(Payment, payment_id)
    invoice = payment.invoice
    if invoice.id != id:
        abort(404)
    invoice.payments.remove(payment)
    invoice.refresh_status()
    safe_delete(payment, "Payment")
    return redirect(url_for("billing.detail", id=id))


# ================================================================ cash closing
def calculate_cash_totals(closing):
    """Cash in / out for the day come from the database, never from the user."""
    day = closing.closing_date
    closing.cash_in = db.session.scalar(db.select(func.coalesce(func.sum(Payment.amount), 0))
                                        .where(Payment.paid_on == day, Payment.method == "Cash"))
    closing.cash_out = db.session.scalar(db.select(func.coalesce(func.sum(Expense.amount), 0))
                                         .where(Expense.expense_date == day, Expense.status == "Paid",
                                                Expense.branch_id == closing.branch_id))


@bp.route("/closings")
def closings():
    stmt = db.select(CashClosing).order_by(CashClosing.closing_date.desc())
    return render_template("billing/closings.html", pagination=paginate(stmt))


@bp.route("/closings/create", methods=["GET", "POST"])
def closing_create():
    form = CashClosingForm()
    if form.validate_on_submit():
        day = form.closing_date.data
        closing = fill_model(CashClosing(closed_by_id=current_user.id), form)
        calculate_cash_totals(closing)
        save(closing, "created", f"Cash closing for {day:%d %b %Y}")
        level = "success" if closing.difference == 0 else "warning"
        flash(f"Day closed. Difference: PKR {closing.difference:,.0f}.", level)
        return redirect(url_for("billing.closings"))
    return render_template("shared/form.html", form=form, title="Daily Cash Closing", cancel_url=url_for("billing.closings"),
                           subtitle="Cash received and expenses paid for the day are calculated automatically.")


@bp.route("/closings/<int:id>/delete", methods=["POST"])
def closing_delete(id):
    closing = db.get_or_404(CashClosing, id)
    safe_delete(closing, f"Cash closing of {closing.closing_date:%d %b %Y}")
    return redirect(url_for("billing.closings"))


@bp.route("/<int:id>/items/<int:item_id>/edit", methods=["GET", "POST"])
def edit_item(id, item_id):
    item = db.get_or_404(InvoiceItem, item_id)
    invoice = item.invoice
    if invoice.id != id:
        abort(404)

    def check():
        if invoice.total < invoice.amount_paid:
            return "The invoice total cannot be less than the amount already paid."
        invoice.refresh_status()
    return edit_record(item, LineItemForm(obj=item), "Invoice item", url_for("billing.detail", id=id), check=check)


@bp.route("/<int:id>/payments/<int:payment_id>/edit", methods=["GET", "POST"])
def edit_payment(id, payment_id):
    payment = db.get_or_404(Payment, payment_id)
    invoice = payment.invoice
    if invoice.id != id:
        abort(404)
    form = PaymentForm(obj=payment, invoice=invoice)
    return edit_record(payment, form, "Payment", url_for("billing.detail", id=id), check=invoice.refresh_status)


@bp.route("/closings/<int:id>/edit", methods=["GET", "POST"])
def closing_edit(id):
    closing = db.get_or_404(CashClosing, id)
    return edit_record(closing, CashClosingForm(obj=closing), "Cash closing", url_for("billing.closings"),
                       check=lambda: calculate_cash_totals(closing))
