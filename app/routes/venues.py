"""Venues CRUD + maintenance/setup holds."""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import login_required

from app.extensions import db
from app.forms.venues import VenueForm, VenueHoldForm
from app.forms.events import times_overlap
from app.models import Venue, VenueHold
from app.utils import edit_record, fill_model, flash_form_errors, paginate, safe_delete, save

bp = Blueprint("venues", __name__, url_prefix="/venues")


@bp.before_request
@login_required
def require_login():
    pass


@bp.route("/")
def index():
    min_capacity = request.args.get("min_capacity", type=int)
    stmt = db.select(Venue).order_by(Venue.name)
    if min_capacity:
        stmt = stmt.where(Venue.capacity >= min_capacity)
    return render_template("venues/index.html", pagination=paginate(stmt), min_capacity=min_capacity)


@bp.route("/create", methods=["GET", "POST"])
def create():
    form = VenueForm()
    if form.validate_on_submit():
        venue = fill_model(Venue(), form)
        save(venue, "created", f"Venue {venue.name} created")
        flash("Venue added.", "success")
        return redirect(url_for("venues.detail", id=venue.id))
    return render_template("shared/form.html", form=form, title="Add Venue", cancel_url=url_for("venues.index"))


@bp.route("/<int:id>")
def detail(id):
    venue = db.get_or_404(Venue, id)
    return render_template("venues/detail.html", venue=venue, hold_form=VenueHoldForm())


@bp.route("/<int:id>/edit", methods=["GET", "POST"])
def edit(id):
    venue = db.get_or_404(Venue, id)
    form = VenueForm(obj=venue)
    if form.validate_on_submit():
        fill_model(venue, form)
        save(venue, "updated", f"Venue {venue.name} updated")
        flash("Venue updated.", "success")
        return redirect(url_for("venues.detail", id=id))
    return render_template("shared/form.html", form=form, title=f"Edit {venue.name}",
                           cancel_url=url_for("venues.detail", id=id))


@bp.route("/<int:id>/delete", methods=["POST"])
def delete(id):
    venue = db.get_or_404(Venue, id)
    if safe_delete(venue, f"Venue {venue.name}"):
        return redirect(url_for("venues.index"))
    return redirect(url_for("venues.detail", id=id))


@bp.route("/<int:id>/holds", methods=["POST"])
def add_hold(id):
    venue = db.get_or_404(Venue, id)
    form = VenueHoldForm()
    if form.validate_on_submit():
        clash = next((h for h in venue.holds if times_overlap(form.start_at.data, form.end_at.data, h.start_at, h.end_at)
                      and not (h.booking and h.booking.status == "Cancelled")), None)
        if clash:
            flash(f"That window overlaps an existing {clash.reason.lower()} hold.", "danger")
        else:
            hold = fill_model(VenueHold(venue=venue), form)
            save(hold, "created", f"{hold.reason} hold added for {venue.name}")
            flash("Venue blocked for that period.", "success")
    else:
        flash_form_errors(form)
    return redirect(url_for("venues.detail", id=id))


@bp.route("/<int:id>/holds/<int:hold_id>/delete", methods=["POST"])
def delete_hold(id, hold_id):
    hold = db.get_or_404(VenueHold, hold_id)
    if hold.venue_id == id and hold.booking_id is None:      # booking holds are managed by the booking
        safe_delete(hold, f"{hold.reason} hold")
    else:
        flash("Booking holds are removed by cancelling or deleting the booking.", "warning")
    return redirect(url_for("venues.detail", id=id))


@bp.route("/<int:id>/holds/<int:hold_id>/edit", methods=["GET", "POST"])
def edit_hold(id, hold_id):
    hold = db.get_or_404(VenueHold, hold_id)
    if hold.venue_id != id:
        abort(404)
    if hold.booking_id is not None:
        flash("Booking holds change automatically when the booking is edited.", "warning")
        return redirect(url_for("venues.detail", id=id))

    def no_overlap():
        for other in hold.venue.holds:
            cancelled = other.booking is not None and other.booking.status == "Cancelled"
            if other.id != hold.id and not cancelled and times_overlap(hold.start_at, hold.end_at,
                                                                       other.start_at, other.end_at):
                return f"That window overlaps an existing {other.reason.lower()} hold."
    return edit_record(hold, VenueHoldForm(obj=hold), f"{hold.reason} hold", url_for("venues.detail", id=id),
                       check=no_overlap)
