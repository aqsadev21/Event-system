"""Reports built from live database aggregates (SUM / COUNT / GROUP BY)."""
import csv
import io
from datetime import date

from flask import Blueprint, Response, render_template, request
from flask_login import login_required
from sqlalchemy import extract, func

from app.extensions import db
from app.models import (Customer, EventBooking, EventType, Expense, InventoryItem, Invoice, Payment, SupplierBill,
                        Venue)

bp = Blueprint("reports", __name__, url_prefix="/reports")


@bp.before_request
@login_required
def require_login():
    pass


def monthly_totals(column_date, column_amount, year):
    """Return 12 numbers: the sum of ``column_amount`` for each month of ``year``."""
    rows = db.session.execute(
        db.select(extract("month", column_date), func.sum(column_amount))
        .where(extract("year", column_date) == year).group_by(extract("month", column_date))).all()
    by_month = {int(month): float(total) for month, total in rows}
    return [by_month.get(m, 0.0) for m in range(1, 13)]


@bp.route("/")
def index():
    year = request.args.get("year", date.today().year, type=int)
    invoices = db.session.scalars(db.select(Invoice).where(Invoice.status != "Cancelled")).all()
    invoiced = sum(i.total for i in invoices)
    received = db.session.scalar(db.select(func.coalesce(func.sum(Payment.amount), 0)))
    expenses_paid = db.session.scalar(db.select(func.coalesce(func.sum(Expense.amount), 0)).where(Expense.status == "Paid"))

    summary = {
        "invoiced": invoiced,
        "received": received,
        "outstanding": sum(i.balance for i in invoices),
        "expenses": db.session.scalar(db.select(func.coalesce(func.sum(Expense.amount), 0))),
        "net_cash": received - expenses_paid,
        "payables": db.session.scalar(db.select(func.coalesce(func.sum(SupplierBill.amount), 0))
                                      .where(SupplierBill.status == "Unpaid")),
        "bookings": db.session.scalar(db.select(func.count(EventBooking.id))),
        "stock_value": sum(i.stock_value for i in db.session.scalars(db.select(InventoryItem))),
        "low_stock": db.session.scalar(db.select(func.count(InventoryItem.id))
                                       .where(InventoryItem.quantity_on_hand <= InventoryItem.reorder_level)),
    }
    bookings_by_status = db.session.execute(
        db.select(EventBooking.status, func.count(EventBooking.id)).group_by(EventBooking.status)).all()
    bookings_by_type = db.session.execute(
        db.select(EventType.name, func.count(EventBooking.id)).join(EventBooking, isouter=True)
        .group_by(EventType.name).order_by(func.count(EventBooking.id).desc())).all()
    venue_usage = db.session.execute(
        db.select(Venue.name, func.count(EventBooking.id), func.coalesce(func.sum(EventBooking.guest_count), 0))
        .join(EventBooking, isouter=True).group_by(Venue.name).order_by(func.count(EventBooking.id).desc())).all()
    expenses_by_category = db.session.execute(
        db.select(Expense.category, func.sum(Expense.amount)).group_by(Expense.category)
        .order_by(func.sum(Expense.amount).desc())).all()
    top_customers = db.session.execute(
        db.select(Customer.name, func.sum(Payment.amount)).join(Invoice, Invoice.customer_id == Customer.id)
        .join(Payment, Payment.invoice_id == Invoice.id).group_by(Customer.name)
        .order_by(func.sum(Payment.amount).desc()).limit(5)).all()

    return render_template(
        "reports/index.html", year=year, summary=summary, bookings_by_status=bookings_by_status,
        bookings_by_type=bookings_by_type, venue_usage=venue_usage, expenses_by_category=expenses_by_category,
        top_customers=top_customers, monthly_revenue=monthly_totals(Payment.paid_on, Payment.amount, year),
        monthly_expenses=monthly_totals(Expense.expense_date, Expense.amount, year))


@bp.route("/export/bookings.csv")
def export_bookings():
    """Download every booking as a CSV spreadsheet."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["Reference", "Title", "Customer", "Event type", "Venue", "Date", "Guests", "Status"])
    for b in db.session.scalars(db.select(EventBooking).order_by(EventBooking.event_date)):
        writer.writerow([b.reference, b.title, b.customer.name, b.event_type.name, b.venue.name,
                         b.event_date.isoformat(), b.guest_count, b.status])
    return Response("﻿" + buffer.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=bookings.csv"})
