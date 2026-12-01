"""Vendors CRUD + the services each vendor supplies (M:N with a rate)."""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import login_required

from app.extensions import db
from app.forms.inventory import VendorForm, VendorServiceForm
from app.models import Vendor, VendorService
from app.utils import edit_record, fill_model, flash_form_errors, paginate, safe_delete, save

bp = Blueprint("vendors", __name__, url_prefix="/vendors")


@bp.before_request
@login_required
def require_login():
    pass


@bp.route("/")
def index():
    q = request.args.get("q", "").strip()
    stmt = db.select(Vendor).order_by(Vendor.name)
    if q:
        stmt = stmt.where(db.or_(Vendor.name.ilike(f"%{q}%"), Vendor.city.ilike(f"%{q}%")))
    return render_template("vendors/index.html", pagination=paginate(stmt), q=q)


@bp.route("/create", methods=["GET", "POST"])
def create():
    form = VendorForm()
    if form.validate_on_submit():
        vendor = fill_model(Vendor(), form)
        save(vendor, "created", f"Vendor {vendor.name} created")
        flash("Vendor added.", "success")
        return redirect(url_for("vendors.detail", id=vendor.id))
    return render_template("shared/form.html", form=form, title="Add Vendor", cancel_url=url_for("vendors.index"))


@bp.route("/<int:id>")
def detail(id):
    return render_template("vendors/detail.html", vendor=db.get_or_404(Vendor, id), service_form=VendorServiceForm())


@bp.route("/<int:id>/edit", methods=["GET", "POST"])
def edit(id):
    vendor = db.get_or_404(Vendor, id)
    form = VendorForm(obj=vendor)
    if form.validate_on_submit():
        fill_model(vendor, form)
        save(vendor, "updated", f"Vendor {vendor.name} updated")
        flash("Vendor updated.", "success")
        return redirect(url_for("vendors.detail", id=id))
    return render_template("shared/form.html", form=form, title=f"Edit {vendor.name}",
                           cancel_url=url_for("vendors.detail", id=id))


@bp.route("/<int:id>/delete", methods=["POST"])
def delete(id):
    vendor = db.get_or_404(Vendor, id)
    if vendor.purchase_orders or vendor.supplier_bills:
        flash("This vendor has purchase orders or bills. Mark it inactive instead.", "danger")
        return redirect(url_for("vendors.detail", id=id))
    safe_delete(vendor, f"Vendor {vendor.name}")
    return redirect(url_for("vendors.index"))


@bp.route("/<int:id>/services", methods=["POST"])
def add_service(id):
    vendor = db.get_or_404(Vendor, id)
    form = VendorServiceForm()
    if form.validate_on_submit():
        if any(s.service_id == form.service_id.data for s in vendor.services):
            flash("This vendor already supplies that service.", "warning")
        else:
            save(fill_model(VendorService(vendor=vendor), form), "created", f"Service linked to {vendor.name}")
            flash("Service linked.", "success")
    else:
        flash_form_errors(form)
    return redirect(url_for("vendors.detail", id=id))


@bp.route("/<int:id>/services/<int:link_id>/delete", methods=["POST"])
def delete_service(id, link_id):
    link = db.get_or_404(VendorService, link_id)
    if link.vendor_id != id:
        abort(404)
    safe_delete(link, f"{link.service.name} link")
    return redirect(url_for("vendors.detail", id=id))


@bp.route("/<int:id>/services/<int:link_id>/edit", methods=["GET", "POST"])
def edit_service(id, link_id):
    link = db.get_or_404(VendorService, link_id)
    if link.vendor_id != id:
        abort(404)
    return edit_record(link, VendorServiceForm(obj=link), "Vendor service", url_for("vendors.detail", id=id))
