"""Invoices CRUD, quotation totals, payments and balance calculations."""
from datetime import date, timedelta

from app.extensions import db
from app.models import CashClosing, Expense, Invoice, InvoiceItem, Payment, Quotation
from tests.conftest import booking_data


def invoice_data(sample, **overrides):
    data = {"customer_id": sample["customer"].id, "booking_id": 0, "issue_date": date.today().isoformat(),
            "due_date": (date.today() + timedelta(days=7)).isoformat(), "discount": 0, "tax_rate": 0, "notes": ""}
    data.update(overrides)
    return data


def make_invoice(client, sample, lines=((("Venue hire", 1, 100000)),), **overrides):
    client.post("/billing/create", data=invoice_data(sample, **overrides))
    invoice = db.session.scalars(db.select(Invoice).order_by(Invoice.id.desc())).first()
    for description, quantity, price in lines:
        client.post(f"/billing/{invoice.id}/items", data={"description": description, "quantity": quantity, "unit_price": price})
    return invoice


def pay(client, invoice, amount, method="Cash"):
    return client.post(f"/billing/{invoice.id}/payments", data={"amount": amount, "method": method,
                                                                 "paid_on": date.today().isoformat(), "reference": ""})


def test_invoice_crud(auth_client, sample):
    invoice = make_invoice(auth_client, sample)
    assert invoice.number == "INV-0001" and invoice.total == 100000
    assert b"INV-0001" in auth_client.get("/billing/").data
    assert auth_client.get(f"/billing/{invoice.id}").status_code == 200
    auth_client.post(f"/billing/{invoice.id}/edit", data=invoice_data(sample, discount=10000))
    assert db.session.get(Invoice, invoice.id).total == 90000
    assert auth_client.post(f"/billing/{invoice.id}/delete").status_code == 302
    assert db.session.get(Invoice, invoice.id) is None
    assert db.session.scalar(db.select(db.func.count(InvoiceItem.id))) == 0


def test_invoice_copies_booking_services(auth_client, sample):
    auth_client.post("/events/create", data=booking_data(sample))
    auth_client.post("/events/1/services", data={"service_id": sample["service"].id, "quantity": 1, "unit_price": "", "notes": ""})
    auth_client.post("/billing/create", data=invoice_data(sample, booking_id=1, copy_services="y"))
    invoice = db.session.scalar(db.select(Invoice))
    descriptions = [i.description for i in invoice.items]
    assert "Venue hire — Emerald Hall" in descriptions and "Photography" in descriptions
    assert invoice.total == 180000 + 60000


def test_invoice_validation(auth_client, sample):
    bad_dates = auth_client.post("/billing/create", data=invoice_data(sample, due_date=(date.today() - timedelta(days=1)).isoformat()))
    assert b"Due date cannot be before the issue date." in bad_dates.data
    auth_client.post("/events/create", data=booking_data(sample))
    wrong_customer = auth_client.post("/billing/create", data=invoice_data(sample, customer_id=sample["other_customer"].id, booking_id=1))
    assert b"This event belongs to a different customer." in wrong_customer.data
    negative = auth_client.post("/billing/create", data=invoice_data(sample, tax_rate=150))
    assert b"Number must be between 0 and 100." in negative.data
    assert db.session.scalar(db.select(db.func.count(Invoice.id))) == 0


def test_totals_with_discount_and_tax(auth_client, sample):
    invoice = make_invoice(auth_client, sample, lines=[("Hall", 1, 100000), ("Catering", 200, 1500)], discount=50000, tax_rate=16)
    assert invoice.subtotal == 400000
    assert invoice.tax_amount == 56000                       # 16% of (400,000 − 50,000)
    assert invoice.total == 406000


def test_partial_and_full_payment_update_balance_and_status(auth_client, sample):
    invoice = make_invoice(auth_client, sample)
    assert invoice.status == "Unpaid" and invoice.balance == 100000
    pay(auth_client, invoice, 40000)
    assert invoice.amount_paid == 40000 and invoice.balance == 60000 and invoice.status == "Partially Paid"
    page = auth_client.get(f"/billing/{invoice.id}")
    assert b"Payment recorded. Remaining balance: PKR 60,000." in page.data
    pay(auth_client, invoice, 60000, "Bank Transfer")
    assert invoice.balance == 0 and invoice.status == "Paid"


def test_overpayment_and_invalid_amounts_are_rejected(auth_client, sample):
    invoice = make_invoice(auth_client, sample)
    response = pay(auth_client, invoice, 150000)
    assert response.status_code == 302
    assert b"Amount exceeds the outstanding balance" in auth_client.get(f"/billing/{invoice.id}").data
    pay(auth_client, invoice, -5)
    pay(auth_client, invoice, "abc")
    assert db.session.scalar(db.select(db.func.count(Payment.id))) == 0


def test_deleting_payment_recalculates_balance(auth_client, sample):
    invoice = make_invoice(auth_client, sample)
    pay(auth_client, invoice, 100000)
    assert invoice.status == "Paid"
    payment = db.session.scalar(db.select(Payment))
    auth_client.post(f"/billing/{invoice.id}/payments/{payment.id}/delete")
    invoice = db.session.get(Invoice, invoice.id)
    assert invoice.status == "Unpaid" and invoice.balance == 100000


def test_cannot_delete_invoice_with_payments(auth_client, sample):
    invoice = make_invoice(auth_client, sample)
    pay(auth_client, invoice, 1000)
    response = auth_client.post(f"/billing/{invoice.id}/delete", follow_redirects=True)
    assert b"cannot be deleted" in response.data
    assert db.session.get(Invoice, invoice.id) is not None


def test_cannot_remove_item_below_amount_paid(auth_client, sample):
    invoice = make_invoice(auth_client, sample)
    pay(auth_client, invoice, 50000)
    item = invoice.items[0]
    response = auth_client.post(f"/billing/{invoice.id}/items/{item.id}/delete", follow_redirects=True)
    assert b"less than the amount already paid" in response.data


def test_cash_closing_uses_database_figures(auth_client, sample):
    invoice = make_invoice(auth_client, sample)
    pay(auth_client, invoice, 30000, "Cash")
    pay(auth_client, invoice, 20000, "Card")                 # not cash — excluded
    db.session.add(Expense(category="Other", description="Fuel", amount=5000, expense_date=date.today(), status="Paid",
                           branch_id=sample["branch"].id))
    db.session.commit()
    data = {"branch_id": sample["branch"].id, "closing_date": date.today().isoformat(), "opening_balance": 10000,
            "counted_amount": 35000, "notes": ""}
    auth_client.post("/billing/closings/create", data=data)
    closing = db.session.scalar(db.select(CashClosing))
    assert closing.cash_in == 30000 and closing.cash_out == 5000
    assert closing.expected_amount == 35000 and closing.difference == 0
    again = auth_client.post("/billing/closings/create", data=data)
    assert b"already been closed for that day" in again.data


def test_quotation_crud_and_totals(auth_client, sample):
    data = {"customer_id": sample["customer"].id, "inquiry_id": 0, "event_type_id": sample["event_type"].id, "package_id": 0,
            "event_date": "", "guest_count": 100, "valid_until": (date.today() + timedelta(days=10)).isoformat(),
            "discount": 5000, "tax_rate": 10, "status": "Draft", "notes": ""}
    assert auth_client.post("/quotations/create", data=data).status_code == 302
    quotation = db.session.scalar(db.select(Quotation))
    auth_client.post(f"/quotations/{quotation.id}/items", data={"description": "Hall", "quantity": 1, "unit_price": 105000})
    assert quotation.subtotal == 105000 and quotation.tax_amount == 10000 and quotation.total == 110000
    auth_client.post(f"/quotations/{quotation.id}/edit", data={**data, "status": "Approved"})
    locked = auth_client.post(f"/quotations/{quotation.id}/items", data={"description": "Extra", "quantity": 1, "unit_price": 1},
                              follow_redirects=True)
    assert b"Approved quotations are locked" in locked.data and len(quotation.items) == 1
    auth_client.post(f"/quotations/{quotation.id}/delete")
    assert db.session.scalar(db.select(db.func.count(Quotation.id))) == 0
