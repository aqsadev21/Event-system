"""UPDATE for every child record, so all four CRUD operations work across the schema."""
from datetime import date, datetime, timedelta

from app.extensions import db
from app.models import (CashClosing, CustomerContact, EventSchedule, EventService, FollowUp, Inquiry, Invoice,
                        InvoiceItem, Menu, MenuItem, Package, PackageItem, Payment, PurchaseOrder, PurchaseOrderItem,
                        Quotation, QuotationItem, RentalOrder, RentalOrderItem, StaffAssignment, SupplierBill, User,
                        Vendor, VendorService, VenueHold)
from tests.conftest import booking_data, make_user

TODAY = date.today()


def add(*objects):
    db.session.add_all(objects)
    db.session.commit()
    return objects[0] if len(objects) == 1 else objects


def test_edit_contact(auth_client, sample):
    contact = add(CustomerContact(customer=sample["customer"], name="Ahmed", relation="Father", phone="0300-1112223"))
    url = f"/customers/{sample['customer'].id}/contacts/{contact.id}/edit"
    assert auth_client.get(url).status_code == 200
    response = auth_client.post(url, data={"name": "Ahmed Khan", "relation": "Father", "phone": "0300-9998887", "email": ""})
    assert response.status_code == 302 and contact.phone == "0300-9998887"
    assert b"Contact name: " not in auth_client.get(response.headers["Location"]).data
    assert b"is-invalid" in auth_client.post(url, data={"name": "", "relation": "", "phone": "bad"}).data


def test_edit_follow_up(auth_client, sample):
    inquiry = add(Inquiry(customer=sample["customer"], event_type=sample["event_type"], guest_count=50, budget=0))
    follow_up = add(FollowUp(inquiry=inquiry, follow_up_date=TODAY, method="Call", outcome="No answer"))
    auth_client.post(f"/inquiries/{inquiry.id}/follow-ups/{follow_up.id}/edit",
                     data={"follow_up_date": TODAY.isoformat(), "method": "Meeting", "outcome": "Visited hall",
                           "next_action_date": ""})
    assert follow_up.method == "Meeting" and follow_up.outcome == "Visited hall"


def test_edit_event_children(auth_client, sample):
    auth_client.post("/events/create", data=booking_data(sample))
    schedule = add(EventSchedule(booking_id=1, activity="Setup", start_time=datetime(2000, 1, 1, 14).time()))
    auth_client.post(f"/events/1/schedules/{schedule.id}/edit",
                     data={"activity": "Stage setup", "start_time": "13:00", "end_time": "16:00", "responsible": "Zain"})
    assert schedule.activity == "Stage setup" and schedule.responsible == "Zain"

    auth_client.post("/events/1/services", data={"service_id": sample["service"].id, "quantity": 1, "unit_price": "", "notes": ""})
    line = db.session.scalar(db.select(EventService))
    auth_client.post(f"/events/1/services/{line.id}/edit",
                     data={"service_id": sample["service"].id, "quantity": 3, "unit_price": 50000, "notes": "discounted"})
    assert line.quantity == 3 and line.total == 150000

    shift = {"staff_id": sample["staff"].id, "duty": "Supervisor", "shift_start": "16:00", "shift_end": "23:00"}
    auth_client.post("/events/1/assignments", data=shift)
    assignment = db.session.scalar(db.select(StaffAssignment))
    response = auth_client.post(f"/events/1/assignments/{assignment.id}/edit", data={**shift, "duty": "Floor lead"})
    assert response.status_code == 302 and assignment.duty == "Floor lead"     # does not clash with itself


def test_edit_quotation_item_and_lock(auth_client, sample):
    quotation = add(Quotation(reference="QT-0001", customer=sample["customer"], guest_count=50, valid_until=TODAY, status="Draft"))
    item = add(QuotationItem(quotation=quotation, description="Hall", quantity=1, unit_price=100000))
    url = f"/quotations/{quotation.id}/items/{item.id}/edit"
    auth_client.post(url, data={"description": "Hall hire", "quantity": 1, "unit_price": 90000})
    assert item.unit_price == 90000 and quotation.total == 90000
    quotation.status = "Approved"
    db.session.commit()
    locked = auth_client.post(url, data={"description": "Hall hire", "quantity": 1, "unit_price": 1}, follow_redirects=True)
    assert b"Approved quotations are locked." in locked.data and item.unit_price == 90000


def make_paid_invoice(sample, paid):
    invoice = Invoice(number="INV-0001", customer=sample["customer"], issue_date=TODAY, due_date=TODAY)
    invoice.items = [InvoiceItem(description="Hall", quantity=1, unit_price=100000)]
    invoice.payments = [Payment(amount=paid, method="Cash", paid_on=TODAY)]
    invoice.refresh_status()
    return add(invoice)


def test_edit_invoice_item_keeps_total_above_paid(auth_client, sample):
    invoice = make_paid_invoice(sample, 60000)
    item = invoice.items[0]
    url = f"/billing/{invoice.id}/items/{item.id}/edit"
    too_low = auth_client.post(url, data={"description": "Hall", "quantity": 1, "unit_price": 50000}, follow_redirects=True)
    assert b"cannot be less than the amount already paid" in too_low.data
    assert db.session.get(InvoiceItem, item.id).unit_price == 100000
    auth_client.post(url, data={"description": "Hall", "quantity": 1, "unit_price": 60000})
    invoice = db.session.get(Invoice, invoice.id)
    assert invoice.total == 60000 and invoice.status == "Paid"


def test_edit_payment_recalculates_status(auth_client, sample):
    invoice = make_paid_invoice(sample, 40000)
    payment = invoice.payments[0]
    url = f"/billing/{invoice.id}/payments/{payment.id}/edit"
    data = {"method": "Cash", "paid_on": TODAY.isoformat(), "reference": ""}
    over = auth_client.post(url, data={**data, "amount": 100001})
    assert b"Amount exceeds the outstanding balance of PKR 100,000.00." in over.data
    auth_client.post(url, data={**data, "amount": 100000})          # own amount counts as available
    assert payment.amount == 100000 and invoice.status == "Paid" and invoice.balance == 0


def test_edit_cash_closing(auth_client, sample):
    closing = add(CashClosing(branch=sample["branch"], closing_date=TODAY, opening_balance=0, counted_amount=0))
    auth_client.post(f"/billing/closings/{closing.id}/edit",
                     data={"branch_id": sample["branch"].id, "closing_date": TODAY.isoformat(), "opening_balance": 5000,
                           "counted_amount": 5000, "notes": "recount"})
    assert closing.opening_balance == 5000 and closing.difference == 0 and closing.notes == "recount"


def test_edit_package_menu_and_vendor_links(auth_client, sample):
    package = add(Package(name="Gold", price=1000, max_guests=10))
    item = add(PackageItem(package=package, service=sample["service"], quantity=1))
    auth_client.post(f"/packages/{package.id}/items/{item.id}/edit", data={"service_id": sample["service"].id, "quantity": 2})
    assert item.quantity == 2

    menu = add(Menu(name="Platinum", cuisine="Pakistani", price_per_head=2500))
    dish = add(MenuItem(menu=menu, name="Biryani", course="Main Course"))
    auth_client.post(f"/menus/{menu.id}/items/{dish.id}/edit", data={"name": "Mutton Biryani", "course": "Main Course"})
    assert dish.name == "Mutton Biryani"

    vendor = add(Vendor(name="Royal Florists", contact_person="K", phone="0300-7654321", city="Lahore"))
    link = add(VendorService(vendor=vendor, service=sample["service"], rate=40000))
    auth_client.post(f"/vendors/{vendor.id}/services/{link.id}/edit", data={"service_id": sample["service"].id, "rate": 42000})
    assert link.rate == 42000


def test_edit_purchase_line_and_bill(auth_client, sample):
    vendor = add(Vendor(name="Crockery House", contact_person="N", phone="0312-1239876", city="Lahore"))
    order = add(PurchaseOrder(reference="PO-0001", vendor=vendor, order_date=TODAY, status="Ordered"))
    line = add(PurchaseOrderItem(purchase_order=order, item=sample["item"], quantity=10, unit_cost=3000))
    auth_client.post(f"/purchasing/orders/{order.id}/items/{line.id}/edit",
                     data={"item_id": sample["item"].id, "quantity": 20, "unit_cost": 2900})
    assert line.quantity == 20 and order.total == 58000

    first = add(SupplierBill(vendor=vendor, purchase_order=order, bill_number="B-1", bill_date=TODAY, due_date=TODAY, amount=100))
    add(SupplierBill(vendor=vendor, purchase_order=order, bill_number="B-2", bill_date=TODAY, due_date=TODAY, amount=100))
    data = {"bill_number": "B-1", "bill_date": TODAY.isoformat(), "due_date": TODAY.isoformat(), "amount": 250, "status": "Unpaid"}
    assert auth_client.post(f"/purchasing/bills/{first.id}/edit", data=data).status_code == 302   # same number is fine
    assert first.amount == 250
    clash = auth_client.post(f"/purchasing/bills/{first.id}/edit", data={**data, "bill_number": "B-2"})
    assert b"already been recorded" in clash.data


def test_edit_rental_line_only_while_reserved(auth_client, sample):
    order = add(RentalOrder(reference="RO-0001", customer=sample["customer"], start_date=TODAY, end_date=TODAY))
    line = add(RentalOrderItem(rental_order=order, item=sample["item"], quantity=10, daily_rate=60))
    url = f"/rentals/{order.id}/items/{line.id}/edit"
    auth_client.post(url, data={"item_id": sample["item"].id, "quantity": 30})
    assert line.quantity == 30
    order.status = "Dispatched"
    db.session.commit()
    blocked = auth_client.post(url, data={"item_id": sample["item"].id, "quantity": 1}, follow_redirects=True)
    assert b"only be changed while the order is Reserved" in blocked.data and line.quantity == 30


def test_edit_venue_hold_checks_overlap(auth_client, sample):
    venue = sample["venue"]
    base = datetime.combine(TODAY + timedelta(days=3), datetime.min.time())
    first = add(VenueHold(venue=venue, reason="Maintenance", start_at=base, end_at=base + timedelta(hours=4)))
    add(VenueHold(venue=venue, reason="Setup", start_at=base + timedelta(hours=6), end_at=base + timedelta(hours=8)))
    fmt = "%Y-%m-%dT%H:%M"
    url = f"/venues/{venue.id}/holds/{first.id}/edit"
    clash = auth_client.post(url, data={"start_at": base.strftime(fmt), "end_at": (base + timedelta(hours=7)).strftime(fmt),
                                        "reason": "Maintenance"}, follow_redirects=True)
    assert b"overlaps an existing setup hold" in clash.data
    auth_client.post(url, data={"start_at": base.strftime(fmt), "end_at": (base + timedelta(hours=5)).strftime(fmt),
                                "reason": "Maintenance"})
    assert db.session.get(VenueHold, first.id).end_at == base + timedelta(hours=5)


def test_admin_can_delete_other_users_but_not_self(auth_client):
    other = make_user("temp@example.com", "Secret123")
    auth_client.post(f"/settings/users/{other.id}/delete")
    assert db.session.get(User, other.id) is None
    response = auth_client.post("/settings/users/1/delete", follow_redirects=True)
    assert b"You cannot delete your own account." in response.data and db.session.get(User, 1) is not None
