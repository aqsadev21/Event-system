"""Event booking CRUD and the server-side business rules behind it."""
from datetime import date, timedelta

import pytest

from app.extensions import db
from app.models import (CateringOrder, DecorationDesign, EventBooking, EventSchedule, EventService, Menu, Quotation,
                        QuotationItem, StaffAssignment, VenueHold)
from tests.conftest import booking_data


def create_booking(client, sample, **overrides):
    return client.post("/events/create", data=booking_data(sample, **overrides))


def test_create_booking_creates_venue_hold(auth_client, sample):
    response = create_booking(auth_client, sample)
    assert response.status_code == 302
    booking = db.session.scalar(db.select(EventBooking))
    assert booking.reference == "EV-0001"
    assert booking.customer.name == "Sara Khan" and booking.venue.name == "Emerald Hall"
    assert booking.venue_hold is not None and booking.venue_hold.venue_id == booking.venue_id
    assert b"Booking EV-0001 created." in auth_client.get(response.headers["Location"]).data


def test_read_booking_list_and_detail(auth_client, sample):
    create_booking(auth_client, sample)
    assert b"EV-0001" in auth_client.get("/events/").data
    assert b"Sara &amp; Ahmed Wedding" in auth_client.get("/events/1").data
    assert b"Sara &amp; Ahmed Wedding" in auth_client.get("/events/calendar?year=%d&month=%d" % (
        (date.today() + timedelta(days=10)).year, (date.today() + timedelta(days=10)).month)).data


def test_update_booking_moves_the_venue_hold(auth_client, sample):
    create_booking(auth_client, sample)
    new_date = date.today() + timedelta(days=20)
    response = auth_client.post("/events/1/edit", data=booking_data(sample, event_date=new_date.isoformat(), guest_count=120))
    assert response.status_code == 302
    booking = db.session.get(EventBooking, 1)
    assert booking.guest_count == 120 and booking.event_date == new_date
    assert booking.venue_hold.start_at.date() == new_date


def test_update_booking_status(auth_client, sample):
    create_booking(auth_client, sample, status="Pending")
    auth_client.post("/events/1/status", data={"status": "Completed"})
    assert db.session.get(EventBooking, 1).status == "Completed"


def test_delete_booking_cascades_to_owned_records(auth_client, sample):
    create_booking(auth_client, sample)
    auth_client.post("/events/1/schedules", data={"activity": "Baraat", "start_time": "19:00", "end_time": "", "responsible": ""})
    auth_client.post("/events/1/services", data={"service_id": sample["service"].id, "quantity": 1, "unit_price": "", "notes": ""})
    assert auth_client.post("/events/1/delete").status_code == 302
    assert db.session.get(EventBooking, 1) is None
    for model in (VenueHold, EventSchedule, EventService):
        assert db.session.scalar(db.select(db.func.count(model.id))) == 0


@pytest.mark.parametrize("overrides, message", [
    ({"event_date": (date.today() - timedelta(days=1)).isoformat()}, b"Event date cannot be in the past."),
    ({"end_time": "17:00"}, b"End time must be after the start time."),
    ({"guest_count": 500}, b"holds at most 300 guests"),
    ({"guest_count": 0}, b"Enter the number of guests."),
    ({"customer_id": 0}, b"Please select a customer."),
    ({"event_date": "not-a-date"}, b"Enter a valid date."),
    ({"title": ""}, b"This field is required."),
])
def test_booking_validation(auth_client, sample, overrides, message):
    response = create_booking(auth_client, sample, **overrides)
    assert response.status_code == 200 and message in response.data
    assert db.session.scalar(db.select(db.func.count(EventBooking.id))) == 0


def test_venue_cannot_be_double_booked(auth_client, sample):
    create_booking(auth_client, sample)
    clash = create_booking(auth_client, sample, title="Another party", start_time="20:00", end_time="23:30")
    assert b"is already booked at that time" in clash.data
    later = create_booking(auth_client, sample, title="Late show", start_time="23:00", end_time="23:59")
    assert later.status_code == 302                           # back-to-back slots are allowed


def test_cancelled_booking_frees_the_venue(auth_client, sample):
    create_booking(auth_client, sample)
    auth_client.post("/events/1/status", data={"status": "Cancelled"})
    assert create_booking(auth_client, sample, title="Replacement").status_code == 302


def test_editing_a_booking_does_not_clash_with_itself(auth_client, sample):
    create_booking(auth_client, sample)
    assert auth_client.post("/events/1/edit", data=booking_data(sample, guest_count=200)).status_code == 302


def test_service_uses_list_price_and_is_not_duplicated(auth_client, sample):
    create_booking(auth_client, sample)
    data = {"service_id": sample["service"].id, "quantity": 2, "unit_price": "", "notes": ""}
    auth_client.post("/events/1/services", data=data)
    auth_client.post("/events/1/services", data=data)
    lines = db.session.scalars(db.select(EventService)).all()
    assert len(lines) == 1 and lines[0].unit_price == 60000 and lines[0].total == 120000


def test_staff_cannot_work_overlapping_shifts(auth_client, sample):
    create_booking(auth_client, sample)
    create_booking(auth_client, sample, title="Second event", venue_id=sample["venue"].id, start_time="10:00", end_time="14:00")
    shift = {"staff_id": sample["staff"].id, "duty": "Supervisor", "shift_start": "12:00", "shift_end": "22:00"}
    assert auth_client.post("/events/1/assignments", data=shift).status_code == 302
    response = auth_client.post("/events/2/assignments", data=shift, follow_redirects=True)
    assert b"Shift clashes with EV-0001" in response.data
    assert db.session.scalar(db.select(db.func.count(StaffAssignment.id))) == 1


def test_catering_and_decoration_crud(auth_client, sample):
    create_booking(auth_client, sample)
    menu = Menu(name="Platinum", cuisine="Pakistani", price_per_head=2500)
    db.session.add(menu)
    db.session.commit()
    auth_client.post("/events/1/catering", data={"menu_id": menu.id, "guest_count": 200, "price_per_head": "", "status": "Planned", "notes": ""})
    order = db.session.scalar(db.select(CateringOrder))
    assert order.price_per_head == 2500 and order.total == 500000
    auth_client.post(f"/events/1/catering/{order.id}/edit", data={"menu_id": menu.id, "guest_count": 220, "price_per_head": "",
                                                               "status": "Confirmed", "notes": ""})
    assert db.session.get(CateringOrder, order.id).guest_count == 220
    auth_client.post("/events/1/decoration", data={"theme": "Royal floral", "color_scheme": "Gold", "budget": 50000,
                                                  "vendor_id": 0, "status": "Draft", "notes": ""})
    design = db.session.scalar(db.select(DecorationDesign))
    assert design.vendor_id is None
    auth_client.post(f"/events/1/decoration/{design.id}/delete")
    auth_client.post(f"/events/1/catering/{order.id}/delete")
    assert db.session.scalar(db.select(db.func.count(CateringOrder.id))) == 0
    assert db.session.scalar(db.select(db.func.count(DecorationDesign.id))) == 0


def test_child_record_must_belong_to_the_booking(auth_client, sample):
    create_booking(auth_client, sample)
    create_booking(auth_client, sample, title="Other", start_time="09:00", end_time="12:00")
    auth_client.post("/events/1/schedules", data={"activity": "Setup", "start_time": "15:00", "end_time": "", "responsible": ""})
    assert auth_client.post("/events/2/schedules/1/delete").status_code == 404


def test_convert_approved_quotation_to_booking(auth_client, sample):
    quotation = Quotation(reference="QT-0001", customer=sample["customer"], event_type=sample["event_type"], guest_count=150,
                          valid_until=date.today() + timedelta(days=5), status="Approved")
    quotation.items = [QuotationItem(service=sample["service"], description="Photography", quantity=1, unit_price=55000)]
    db.session.add(quotation)
    db.session.commit()
    form_page = auth_client.get(f"/events/create?quotation_id={quotation.id}")
    assert b"New Booking from QT-0001" in form_page.data
    response = auth_client.post(f"/events/create?quotation_id={quotation.id}", data=booking_data(sample, guest_count=150))
    assert response.status_code == 302
    booking = db.session.scalar(db.select(EventBooking))
    assert booking.quotation_id == quotation.id and quotation.status == "Converted"
    assert booking.services[0].unit_price == 55000          # approved price is carried over
