"""Quotations CRUD, line items and total calculation."""
from datetime import date, timedelta

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import login_required

from app.extensions import db
from app.forms.sales import LineItemForm, QuotationForm
from app.models import Customer, Package, Quotation, QuotationItem
from app.models.base import next_reference
from app.utils import edit_record, fill_model, flash_form_errors, paginate, safe_delete, save

bp = Blueprint("quotations", __name__, url_prefix="/quotations")


@bp.before_request
@login_required
def require_login():
    pass


def add_package_items(quotation, package_id):
    """Copy each service of the chosen package onto the quotation as a priced line."""
    package = db.session.get(Package, package_id)
    if package:
        for item in package.items:
            quotation.items.append(QuotationItem(service_id=item.service_id, description=item.service.name,
                                                 quantity=item.quantity, unit_price=item.service.unit_price))


@bp.route("/")
def index():
    status = request.args.get("status", "")
    q = request.args.get("q", "").strip()
    stmt = db.select(Quotation).join(Customer).order_by(Quotation.created_at.desc())
    if status:
        stmt = stmt.where(Quotation.status == status)
    if q:
        stmt = stmt.where(db.or_(Quotation.reference.ilike(f"%{q}%"), Customer.name.ilike(f"%{q}%")))
    return render_template("quotations/index.html", pagination=paginate(stmt), status=status, q=q,
                           statuses=Quotation.STATUSES)


@bp.route("/create", methods=["GET", "POST"])
def create():
    form = QuotationForm(valid_until=date.today() + timedelta(days=14))
    if form.validate_on_submit():
        quotation = fill_model(Quotation(reference=next_reference(Quotation, "QT-")), form)
        add_package_items(quotation, form.package_id.data)
        save(quotation, "created", f"Quotation {quotation.reference} created")
        flash(f"Quotation {quotation.reference} created.", "success")
        return redirect(url_for("quotations.detail", id=quotation.id))
    return render_template("shared/form.html", form=form, title="Create Quotation",
                           cancel_url=url_for("quotations.index"))


@bp.route("/<int:id>")
def detail(id):
    quotation = db.get_or_404(Quotation, id)
    return render_template("quotations/detail.html", quotation=quotation, item_form=LineItemForm())


@bp.route("/<int:id>/edit", methods=["GET", "POST"])
def edit(id):
    quotation = db.get_or_404(Quotation, id)
    old_package = quotation.package_id
    form = QuotationForm(obj=quotation)
    if form.validate_on_submit():
        fill_model(quotation, form)
        if quotation.package_id and quotation.package_id != old_package:
            add_package_items(quotation, quotation.package_id)
        save(quotation, "updated", f"Quotation {quotation.reference} updated")
        flash("Quotation updated.", "success")
        return redirect(url_for("quotations.detail", id=id))
    return render_template("shared/form.html", form=form, title=f"Edit {quotation.reference}",
                           cancel_url=url_for("quotations.detail", id=id))


@bp.route("/<int:id>/delete", methods=["POST"])
def delete(id):
    quotation = db.get_or_404(Quotation, id)
    if quotation.bookings:
        flash("This quotation was converted to a booking and cannot be deleted.", "danger")
        return redirect(url_for("quotations.detail", id=id))
    safe_delete(quotation, f"Quotation {quotation.reference}")
    return redirect(url_for("quotations.index"))


@bp.route("/<int:id>/items", methods=["POST"])
def add_item(id):
    quotation = db.get_or_404(Quotation, id)
    form = LineItemForm()
    if quotation.status in ("Approved", "Converted"):
        flash("Approved quotations are locked. Create a new quotation for changes.", "warning")
    elif form.validate_on_submit():
        save(fill_model(QuotationItem(quotation=quotation), form), "created",
             f"Item added to {quotation.reference}")
        flash("Item added — totals recalculated.", "success")
    else:
        flash_form_errors(form)
    return redirect(url_for("quotations.detail", id=id))


@bp.route("/<int:id>/items/<int:item_id>/delete", methods=["POST"])
def delete_item(id, item_id):
    item = db.get_or_404(QuotationItem, item_id)
    if item.quotation_id != id:
        abort(404)
    if item.quotation.status in ("Approved", "Converted"):
        flash("Approved quotations are locked.", "warning")
    else:
        safe_delete(item, f"Item '{item.description}'")
    return redirect(url_for("quotations.detail", id=id))


@bp.route("/<int:id>/items/<int:item_id>/edit", methods=["GET", "POST"])
def edit_item(id, item_id):
    item = db.get_or_404(QuotationItem, item_id)
    if item.quotation_id != id:
        abort(404)
    if item.quotation.status in ("Approved", "Converted"):
        flash("Approved quotations are locked.", "warning")
        return redirect(url_for("quotations.detail", id=id))
    return edit_record(item, LineItemForm(obj=item), "Quotation item", url_for("quotations.detail", id=id))
