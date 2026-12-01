"""Inquiries (sales leads) CRUD, follow-ups and conversion to a quotation."""
from datetime import date, timedelta

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.forms.customers import FollowUpForm, InquiryForm
from app.models import Customer, FollowUp, Inquiry, Quotation
from app.models.base import next_reference
from app.utils import edit_record, fill_model, flash_form_errors, paginate, safe_delete, save

bp = Blueprint("inquiries", __name__, url_prefix="/inquiries")


@bp.before_request
@login_required
def require_login():
    pass


@bp.route("/")
def index():
    status = request.args.get("status", "")
    q = request.args.get("q", "").strip()
    stmt = db.select(Inquiry).join(Customer).order_by(Inquiry.created_at.desc())
    if status:
        stmt = stmt.where(Inquiry.status == status)
    if q:
        stmt = stmt.where(Customer.name.ilike(f"%{q}%"))
    return render_template("inquiries/index.html", pagination=paginate(stmt), status=status, q=q,
                           statuses=Inquiry.STATUSES)


@bp.route("/create", methods=["GET", "POST"])
def create():
    form = InquiryForm()
    if request.method == "GET" and request.args.get("customer_id", type=int):
        form.customer_id.data = request.args.get("customer_id", type=int)
    if form.validate_on_submit():
        inquiry = fill_model(Inquiry(), form)
        customer = db.session.get(Customer, inquiry.customer_id)   # relationship isn't loaded until flush
        save(inquiry, "created", f"Inquiry from {customer.name} created")
        flash("Inquiry recorded.", "success")
        return redirect(url_for("inquiries.detail", id=inquiry.id))
    return render_template("shared/form.html", form=form, title="New Inquiry", cancel_url=url_for("inquiries.index"))


@bp.route("/<int:id>")
def detail(id):
    inquiry = db.get_or_404(Inquiry, id)
    return render_template("inquiries/detail.html", inquiry=inquiry, follow_up_form=FollowUpForm(follow_up_date=date.today()))


@bp.route("/<int:id>/edit", methods=["GET", "POST"])
def edit(id):
    inquiry = db.get_or_404(Inquiry, id)
    form = InquiryForm(obj=inquiry)
    if form.validate_on_submit():
        fill_model(inquiry, form)
        save(inquiry, "updated", f"Inquiry #{inquiry.id} updated")
        flash("Inquiry updated.", "success")
        return redirect(url_for("inquiries.detail", id=id))
    return render_template("shared/form.html", form=form, title=f"Edit Inquiry #{id}",
                           cancel_url=url_for("inquiries.detail", id=id))


@bp.route("/<int:id>/delete", methods=["POST"])
def delete(id):
    inquiry = db.get_or_404(Inquiry, id)
    safe_delete(inquiry, f"Inquiry #{inquiry.id}")
    return redirect(url_for("inquiries.index"))


@bp.route("/<int:id>/follow-ups", methods=["POST"])
def add_follow_up(id):
    inquiry = db.get_or_404(Inquiry, id)
    form = FollowUpForm()
    if form.validate_on_submit():
        follow_up = fill_model(FollowUp(inquiry=inquiry, user_id=current_user.id), form)
        if inquiry.status == "New":
            inquiry.status = "Contacted"
        save(follow_up, "created", f"Follow-up logged for inquiry #{inquiry.id}")
        flash("Follow-up recorded.", "success")
    else:
        flash_form_errors(form)
    return redirect(url_for("inquiries.detail", id=id))


@bp.route("/<int:id>/follow-ups/<int:follow_up_id>/delete", methods=["POST"])
def delete_follow_up(id, follow_up_id):
    follow_up = db.get_or_404(FollowUp, follow_up_id)
    if follow_up.inquiry_id == id:
        safe_delete(follow_up, "Follow-up")
    return redirect(url_for("inquiries.detail", id=id))


@bp.route("/<int:id>/convert", methods=["POST"])
def convert_to_quotation(id):
    """Workflow step: inquiry -> draft quotation pre-filled from the inquiry."""
    inquiry = db.get_or_404(Inquiry, id)
    quotation = Quotation(
        reference=next_reference(Quotation, "QT-"), customer_id=inquiry.customer_id, inquiry_id=inquiry.id,
        event_type_id=inquiry.event_type_id, event_date=inquiry.event_date, guest_count=inquiry.guest_count,
        valid_until=date.today() + timedelta(days=14), notes=inquiry.notes)
    inquiry.status = "Quoted"
    save(quotation, "created", f"Quotation {quotation.reference} created from inquiry #{inquiry.id}")
    flash(f"Draft quotation {quotation.reference} created. Add the line items below.", "success")
    return redirect(url_for("quotations.detail", id=quotation.id))


@bp.route("/<int:id>/follow-ups/<int:follow_up_id>/edit", methods=["GET", "POST"])
def edit_follow_up(id, follow_up_id):
    follow_up = db.get_or_404(FollowUp, follow_up_id)
    if follow_up.inquiry_id != id:
        abort(404)
    return edit_record(follow_up, FollowUpForm(obj=follow_up), "Follow-up", url_for("inquiries.detail", id=id))
