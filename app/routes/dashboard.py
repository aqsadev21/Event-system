"""Dashboard with live statistics, plus the per-page cookie preference."""
from datetime import date, timedelta

from flask import Blueprint, abort, make_response, redirect, render_template, request, session, url_for
from flask_login import login_required
from sqlalchemy import func

from app.extensions import db
from app.models import (Customer, EventBooking, EventType, InventoryItem, Invoice, Payment, Task)
from app.utils import PER_PAGE_COOKIE, PER_PAGE_OPTIONS

bp = Blueprint("dashboard", __name__)


@bp.route("/")
@login_required
def index():
    today = date.today()
    stats = {
        "events": db.session.scalar(db.select(func.count(EventBooking.id)).where(EventBooking.status != "Cancelled")),
        "upcoming": db.session.scalar(db.select(func.count(EventBooking.id)).where(
            EventBooking.event_date >= today, EventBooking.status.in_(["Pending", "Confirmed"]))),
        "customers": db.session.scalar(db.select(func.count(Customer.id))),
        "revenue": db.session.scalar(db.select(func.coalesce(func.sum(Payment.amount), 0))),
        "pending_tasks": db.session.scalar(db.select(func.count(Task.id)).where(Task.status != "Done")),
    }
    upcoming_events = db.session.scalars(
        db.select(EventBooking).where(EventBooking.event_date >= today, EventBooking.status != "Cancelled")
        .order_by(EventBooking.event_date, EventBooking.start_time).limit(5)).all()
    open_tasks = db.session.scalars(
        db.select(Task).where(Task.status != "Done").order_by(Task.due_date).limit(6)).all()
    low_stock = db.session.scalars(
        db.select(InventoryItem).where(InventoryItem.quantity_on_hand <= InventoryItem.reorder_level)
        .order_by(InventoryItem.quantity_on_hand).limit(5)).all()
    unpaid_invoices = [i for i in db.session.scalars(
        db.select(Invoice).where(Invoice.status.in_(["Unpaid", "Partially Paid"])).order_by(Invoice.due_date))]

    # revenue received per day for the last 7 days (for the chart)
    week_start = today - timedelta(days=6)
    daily = dict(db.session.execute(
        db.select(Payment.paid_on, func.sum(Payment.amount)).where(Payment.paid_on >= week_start)
        .group_by(Payment.paid_on)).all())
    revenue_days = [(week_start + timedelta(days=i)) for i in range(7)]
    revenue_series = [{"label": d.strftime("%a"), "value": float(daily.get(d, 0))} for d in revenue_days]

    events_by_type = db.session.execute(
        db.select(EventType.name, func.count(EventBooking.id)).join(EventBooking)
        .group_by(EventType.name).order_by(func.count(EventBooking.id).desc())).all()

    recent_ids = session.get("recent_events", [])          # stored in the Flask session
    recent = [e for e in (db.session.get(EventBooking, i) for i in recent_ids) if e]

    return render_template("dashboard.html", stats=stats, upcoming_events=upcoming_events, open_tasks=open_tasks,
                           low_stock=low_stock, outstanding=sum(i.balance for i in unpaid_invoices),
                           unpaid_count=len(unpaid_invoices), revenue_series=revenue_series,
                           events_by_type=events_by_type, recent=recent)


@bp.route("/preferences/per-page", methods=["POST"])
@login_required
def set_per_page():
    """Remember how many rows the user wants per list page — stored in a cookie for 1 year."""
    value = request.form.get("per_page", type=int)
    if value not in PER_PAGE_OPTIONS:
        abort(400)
    back = request.referrer if request.referrer and request.referrer.startswith(request.host_url) else url_for("dashboard.index")
    response = make_response(redirect(back))
    response.set_cookie(PER_PAGE_COOKIE, str(value), max_age=60 * 60 * 24 * 365, httponly=True, samesite="Lax",
                        secure=request.is_secure)
    return response
