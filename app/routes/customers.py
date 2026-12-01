"""Customers CRUD + their contact people."""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import login_required
from sqlalchemy import or_

from app.extensions import db
from app.forms.customers import ContactForm, CustomerForm
from app.models import Customer, CustomerContact
from app.utils import edit_record, fill_model, flash_form_errors, paginate, safe_delete, save

bp = Blueprint("customers", __name__, url_prefix="/customers")


@bp.before_request
@login_required
def require_login():
    """Every route in this blueprint needs a logged-in user."""


@bp.route("/")
def index():
    q = request.args.get("q", "").strip()
    status = request.args.get("status", "")
    city = request.args.get("city", "")
    stmt = db.select(Customer).order_by(Customer.name)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Customer.name.ilike(like), Customer.email.ilike(like), Customer.phone.ilike(like)))
    if status:
        stmt = stmt.where(Customer.status == status)
    if city:
        stmt = stmt.where(Customer.city == city)
    cities = db.session.scalars(db.select(Customer.city).distinct().order_by(Customer.city)).all()
    return render_template("customers/index.html", pagination=paginate(stmt), q=q, status=status,
                           city=city, cities=cities, statuses=Customer.STATUSES)


@bp.route("/create", methods=["GET", "POST"])
def create():
    form = CustomerForm()
    if form.validate_on_submit():
        customer = fill_model(Customer(), form)
        save(customer, "created", f"Customer {customer.name} created")
        flash("Customer added successfully.", "success")
        return redirect(url_for("customers.detail", id=customer.id))
    return render_template("customers/create.html", form=form, title="Add Customer",
                           cancel_url=url_for("customers.index"))


@bp.route("/<int:id>")
def detail(id):
    customer = db.get_or_404(Customer, id)
    return render_template("customers/detail.html", customer=customer, contact_form=ContactForm())


@bp.route("/<int:id>/edit", methods=["GET", "POST"])
def edit(id):
    customer = db.get_or_404(Customer, id)
    form = CustomerForm(obj=customer)
    if form.validate_on_submit():
        fill_model(customer, form)
        save(customer, "updated", f"Customer {customer.name} updated")
        flash("Customer updated.", "success")
        return redirect(url_for("customers.detail", id=customer.id))
    return render_template("customers/edit.html", form=form, title=f"Edit {customer.name}", customer=customer,
                           cancel_url=url_for("customers.detail", id=id))


@bp.route("/<int:id>/delete", methods=["POST"])
def delete(id):
    customer = db.get_or_404(Customer, id)
    if safe_delete(customer, f"Customer {customer.name}"):
        return redirect(url_for("customers.index"))
    return redirect(url_for("customers.detail", id=id))


# ---------------------------------------------------------------- contacts (child records)
@bp.route("/<int:id>/contacts", methods=["POST"])
def add_contact(id):
    customer = db.get_or_404(Customer, id)
    form = ContactForm()
    if form.validate_on_submit():
        contact = fill_model(CustomerContact(customer=customer), form)
        save(contact, "created", f"Contact {contact.name} added to {customer.name}")
        flash("Contact added.", "success")
    else:
        flash_form_errors(form)
    return redirect(url_for("customers.detail", id=id))


@bp.route("/<int:id>/contacts/<int:contact_id>/delete", methods=["POST"])
def delete_contact(id, contact_id):
    contact = db.get_or_404(CustomerContact, contact_id)
    if contact.customer_id != id:
        return redirect(url_for("customers.detail", id=id))
    safe_delete(contact, f"Contact {contact.name}")
    return redirect(url_for("customers.detail", id=id))


@bp.route("/<int:id>/contacts/<int:contact_id>/edit", methods=["GET", "POST"])
def edit_contact(id, contact_id):
    contact = db.get_or_404(CustomerContact, contact_id)
    if contact.customer_id != id:
        abort(404)
    return edit_record(contact, ContactForm(obj=contact), f"Contact {contact.name}", url_for("customers.detail", id=id))
