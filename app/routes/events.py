"""Event bookings CRUD, calendar, and the booking's child records
(run-sheet, services, staff assignments, catering and decoration)."""
import calendar as cal
from datetime import date, datetime

from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.forms.events import (AssignmentForm, BookingForm, BookingStatusForm, CateringOrderForm, DecorationForm,
                              EventServiceForm, ScheduleForm)
from app.models import (CateringOrder, Customer, DecorationDesign, EventBooking, EventSchedule, EventService, Menu,
                        Quotation, Service, Staff, StaffAssignment, VenueHold)
from app.models.base import next_reference
from app.utils import edit_record, fill_model, flash_form_errors, paginate, safe_delete, save

bp = Blueprint("events", __name__, url_prefix="/events")
RECENT_LIMIT = 5


@bp.before_request
@login_required
def require_login():
    pass


def sync_venue_hold(booking):
    """Keep the booking's VenueHold in step with its venue, date and times."""
    start = datetime.combine(booking.event_date, booking.start_time)
    end = datetime.combine(booking.event_date, booking.end_time)
    if booking.venue_hold is None:
        booking.venue_hold = VenueHold(reason="Booking", start_at=start, end_at=end, venue_id=booking.venue_id)
    else:
        booking.venue_hold.venue_id, booking.venue_hold.start_at, booking.venue_hold.end_at = booking.venue_id, start, end


def remember_recent(booking_id):
    """Store the last few viewed bookings in the session (shown on the dashboard)."""
    recent = [i for i in session.get("recent_events", []) if i != booking_id]
    session["recent_events"] = ([booking_id] + recent)[:RECENT_LIMIT]


def get_child(model, child_id, booking_id):
    """Load a child record and make sure it really belongs to this booking."""
    child = db.get_or_404(model, child_id)
    if child.booking_id != booking_id:
        abort(404)
    return child


# ---------------------------------------------------------------- bookings CRUD
@bp.route("/")
def index():
    status = request.args.get("status", "")
    q = request.args.get("q", "").strip()
    when = request.args.get("when", "")
    stmt = db.select(EventBooking).join(Customer)
    if status:
        stmt = stmt.where(EventBooking.status == status)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(db.or_(EventBooking.title.ilike(like), EventBooking.reference.ilike(like),
                                 Customer.name.ilike(like)))
    if when == "upcoming":
        stmt = stmt.where(EventBooking.event_date >= date.today()).order_by(EventBooking.event_date)
    elif when == "past":
        stmt = stmt.where(EventBooking.event_date < date.today()).order_by(EventBooking.event_date.desc())
    else:
        stmt = stmt.order_by(EventBooking.event_date.desc())
    return render_template("events/index.html", pagination=paginate(stmt), status=status, q=q, when=when,
                           statuses=EventBooking.STATUSES)


@bp.route("/create", methods=["GET", "POST"])
def create():
    quotation = db.session.get(Quotation, request.args.get("quotation_id", type=int) or 0)
    form = BookingForm()
    if request.method == "GET" and quotation:           # pre-fill from an approved quotation
        form.customer_id.data, form.event_type_id.data = quotation.customer_id, quotation.event_type_id or 0
        form.package_id.data, form.event_date.data = quotation.package_id or 0, quotation.event_date
        form.guest_count.data = quotation.guest_count
        form.title.data = f"{quotation.customer.name} {quotation.event_type.name if quotation.event_type else 'Event'}"
    if form.validate_on_submit():
        booking = fill_model(EventBooking(reference=next_reference(EventBooking, "EV-"),
                                          created_by_id=current_user.id), form)
        sync_venue_hold(booking)
        if quotation:
            booking.quotation_id = quotation.id
            quotation.status = "Converted"
            for item in quotation.items:
                if item.service_id and all(s.service_id != item.service_id for s in booking.services):
                    booking.services.append(EventService(service_id=item.service_id, quantity=item.quantity,
                                                         unit_price=item.unit_price))
        save(booking, "created", f"Booking {booking.reference} created")
        flash(f"Booking {booking.reference} created.", "success")
        return redirect(url_for("events.detail", id=booking.id))
    title = f"New Booking from {quotation.reference}" if quotation else "Create Event Booking"
    return render_template("shared/form.html", form=form, title=title, cancel_url=url_for("events.index"),
                           subtitle="Venue availability, capacity and dates are checked on the server.")


@bp.route("/<int:id>")
def detail(id):
    booking = db.get_or_404(EventBooking, id)
    remember_recent(booking.id)
    forms = {
        "status": BookingStatusForm(obj=booking),
        "schedule": ScheduleForm(),
        "service": EventServiceForm(),
        "assignment": AssignmentForm(),
        "catering": CateringOrderForm(guest_count=booking.guest_count),
        "decoration": DecorationForm(),
    }
    return render_template("events/detail.html", booking=booking, forms=forms)


@bp.route("/<int:id>/edit", methods=["GET", "POST"])
def edit(id):
    booking = db.get_or_404(EventBooking, id)
    form = BookingForm(obj=booking)
    if form.validate_on_submit():
        fill_model(booking, form)
        sync_venue_hold(booking)
        save(booking, "updated", f"Booking {booking.reference} updated")
        flash("Booking updated.", "success")
        return redirect(url_for("events.detail", id=id))
    return render_template("shared/form.html", form=form, title=f"Edit {booking.reference}",
                           cancel_url=url_for("events.detail", id=id))


@bp.route("/<int:id>/status", methods=["POST"])
def update_status(id):
    booking = db.get_or_404(EventBooking, id)
    form = BookingStatusForm()
    if form.validate_on_submit():
        old = booking.status
        booking.status = form.status.data
        save(booking, "updated", f"Booking {booking.reference} status {old} → {booking.status}")
        flash(f"Status changed to {booking.status}.", "success")
    else:
        flash_form_errors(form)
    return redirect(url_for("events.detail", id=id))


@bp.route("/<int:id>/delete", methods=["POST"])
def delete(id):
    booking = db.get_or_404(EventBooking, id)
    if safe_delete(booking, f"Booking {booking.reference}"):
        session["recent_events"] = [i for i in session.get("recent_events", []) if i != id]
        return redirect(url_for("events.index"))
    return redirect(url_for("events.detail", id=id))


@bp.route("/calendar")
def calendar():
    today = date.today()
    year = request.args.get("year", today.year, type=int)
    month = request.args.get("month", today.month, type=int)
    if not 1 <= month <= 12:
        month, year = today.month, today.year
    first, last_day = date(year, month, 1), cal.monthrange(year, month)[1]
    bookings = db.session.scalars(db.select(EventBooking).where(
        EventBooking.event_date.between(first, date(year, month, last_day))).order_by(EventBooking.start_time)).all()
    by_day = {}
    for booking in bookings:
        by_day.setdefault(booking.event_date.day, []).append(booking)
    prev_month = (year, month - 1) if month > 1 else (year - 1, 12)
    next_month = (year, month + 1) if month < 12 else (year + 1, 1)
    return render_template("events/calendar.html", weeks=cal.Calendar(firstweekday=0).monthdayscalendar(year, month),
                           by_day=by_day, month_name=first.strftime("%B %Y"), year=year, month=month,
                           prev_month=prev_month, next_month=next_month)


# ---------------------------------------------------------------- run-sheet (schedule)
@bp.route("/<int:id>/schedules", methods=["POST"])
def add_schedule(id):
    booking = db.get_or_404(EventBooking, id)
    form = ScheduleForm()
    if form.validate_on_submit():
        save(fill_model(EventSchedule(booking=booking), form), "created", f"Run-sheet item added to {booking.reference}")
        flash("Schedule item added.", "success")
    else:
        flash_form_errors(form)
    return redirect(url_for("events.detail", id=id, _anchor="schedule"))


@bp.route("/<int:id>/schedules/<int:child_id>/delete", methods=["POST"])
def delete_schedule(id, child_id):
    item = get_child(EventSchedule, child_id, id)
    safe_delete(item, "Schedule item")
    return redirect(url_for("events.detail", id=id, _anchor="schedule"))


# ---------------------------------------------------------------- services (M:N with price)
@bp.route("/<int:id>/services", methods=["POST"])
def add_service(id):
    booking = db.get_or_404(EventBooking, id)
    form = EventServiceForm()
    if form.validate_on_submit():
        if any(s.service_id == form.service_id.data for s in booking.services):
            flash("That service is already on this event — edit the quantity instead.", "warning")
        else:
            service = db.session.get(Service, form.service_id.data)
            line = fill_model(EventService(booking=booking), form)
            line.unit_price = form.unit_price.data if form.unit_price.data is not None else service.unit_price
            save(line, "created", f"{service.name} added to {booking.reference}")
            flash("Service added.", "success")
    else:
        flash_form_errors(form)
    return redirect(url_for("events.detail", id=id, _anchor="services"))


@bp.route("/<int:id>/services/<int:child_id>/delete", methods=["POST"])
def delete_service(id, child_id):
    line = get_child(EventService, child_id, id)
    safe_delete(line, f"Service {line.service.name}")
    return redirect(url_for("events.detail", id=id, _anchor="services"))


# ---------------------------------------------------------------- staff assignments
@bp.route("/<int:id>/assignments", methods=["POST"])
def add_assignment(id):
    booking = db.get_or_404(EventBooking, id)
    form = AssignmentForm(booking=booking)
    if form.validate_on_submit():
        assignment = fill_model(StaffAssignment(booking=booking), form)
        member = db.session.get(Staff, assignment.staff_id)          # relationship isn't loaded until flush
        save(assignment, "created", f"{member.name} assigned to {booking.reference}")
        flash("Staff member assigned.", "success")
    else:
        flash_form_errors(form)
    return redirect(url_for("events.detail", id=id, _anchor="staff"))


@bp.route("/<int:id>/assignments/<int:child_id>/delete", methods=["POST"])
def delete_assignment(id, child_id):
    assignment = get_child(StaffAssignment, child_id, id)
    safe_delete(assignment, f"Assignment of {assignment.staff.name}")
    return redirect(url_for("events.detail", id=id, _anchor="staff"))


# ---------------------------------------------------------------- catering orders
@bp.route("/<int:id>/catering", methods=["POST"])
def add_catering(id):
    booking = db.get_or_404(EventBooking, id)
    form = CateringOrderForm()
    if form.validate_on_submit():
        menu = db.session.get(Menu, form.menu_id.data)
        order = fill_model(CateringOrder(booking=booking), form)
        order.price_per_head = form.price_per_head.data or menu.price_per_head
        save(order, "created", f"Catering ({menu.name}) added to {booking.reference}")
        flash("Catering order added.", "success")
    else:
        flash_form_errors(form)
    return redirect(url_for("events.detail", id=id, _anchor="catering"))


@bp.route("/<int:id>/catering/<int:child_id>/edit", methods=["GET", "POST"])
def edit_catering(id, child_id):
    order = get_child(CateringOrder, child_id, id)
    form = CateringOrderForm(obj=order)
    if form.validate_on_submit():
        fill_model(order, form)
        order.price_per_head = form.price_per_head.data or order.menu.price_per_head
        save(order, "updated", f"Catering order #{order.id} updated")
        flash("Catering order updated.", "success")
        return redirect(url_for("events.detail", id=id, _anchor="catering"))
    return render_template("shared/form.html", form=form, title="Edit Catering Order",
                           cancel_url=url_for("events.detail", id=id))


@bp.route("/<int:id>/catering/<int:child_id>/delete", methods=["POST"])
def delete_catering(id, child_id):
    order = get_child(CateringOrder, child_id, id)
    safe_delete(order, "Catering order")
    return redirect(url_for("events.detail", id=id, _anchor="catering"))


# ---------------------------------------------------------------- decoration designs
@bp.route("/<int:id>/decoration", methods=["POST"])
def add_decoration(id):
    booking = db.get_or_404(EventBooking, id)
    form = DecorationForm()
    if form.validate_on_submit():
        design = fill_model(DecorationDesign(booking=booking), form)
        save(design, "created", f"Decoration '{design.theme}' added to {booking.reference}")
        flash("Decoration design added.", "success")
    else:
        flash_form_errors(form)
    return redirect(url_for("events.detail", id=id, _anchor="decoration"))


@bp.route("/<int:id>/decoration/<int:child_id>/edit", methods=["GET", "POST"])
def edit_decoration(id, child_id):
    design = get_child(DecorationDesign, child_id, id)
    form = DecorationForm(obj=design)
    if form.validate_on_submit():
        fill_model(design, form)
        save(design, "updated", f"Decoration '{design.theme}' updated")
        flash("Decoration design updated.", "success")
        return redirect(url_for("events.detail", id=id, _anchor="decoration"))
    return render_template("shared/form.html", form=form, title="Edit Decoration Design",
                           cancel_url=url_for("events.detail", id=id))


@bp.route("/<int:id>/decoration/<int:child_id>/delete", methods=["POST"])
def delete_decoration(id, child_id):
    design = get_child(DecorationDesign, child_id, id)
    safe_delete(design, f"Decoration '{design.theme}'")
    return redirect(url_for("events.detail", id=id, _anchor="decoration"))


# ---------------------------------------------------------------- edit child records
@bp.route("/<int:id>/schedules/<int:child_id>/edit", methods=["GET", "POST"])
def edit_schedule(id, child_id):
    item = get_child(EventSchedule, child_id, id)
    return edit_record(item, ScheduleForm(obj=item), "Run-sheet item",
                       url_for("events.detail", id=id, _anchor="schedule"))


@bp.route("/<int:id>/services/<int:child_id>/edit", methods=["GET", "POST"])
def edit_service(id, child_id):
    line = get_child(EventService, child_id, id)
    form = EventServiceForm(obj=line)

    def keep_list_price():                 # blank price field = use the service's list price
        if form.unit_price.data is None:
            line.unit_price = db.session.get(Service, line.service_id).unit_price
    return edit_record(line, form, "Event service", url_for("events.detail", id=id, _anchor="services"),
                       check=keep_list_price)


@bp.route("/<int:id>/assignments/<int:child_id>/edit", methods=["GET", "POST"])
def edit_assignment(id, child_id):
    assignment = get_child(StaffAssignment, child_id, id)
    form = AssignmentForm(obj=assignment, booking=assignment.booking)
    return edit_record(assignment, form, "Staff assignment", url_for("events.detail", id=id, _anchor="staff"))
