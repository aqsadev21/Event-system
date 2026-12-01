"""Create / read / update / delete for every remaining required module.

Each case lists: list URL, create URL, valid form data, the model, a field to
change on edit, and the endpoint prefix used for /<id>, /<id>/edit, /<id>/delete.
"""
from datetime import date, timedelta

import pytest

from app.extensions import db
from app.models import (Branch, EventType, Expense, FollowUp, Inquiry, InventoryCategory, Menu, MenuItem, Package,
                        PackageItem, Service, Staff, Task, TransportTrip, Vendor, VendorService, Venue)

TODAY = date.today().isoformat()
SOON = (date.today() + timedelta(days=5)).isoformat()


def cases(sample):
    return [
        ("/inquiries/", "/inquiries", Inquiry, "guest_count", 250,
         {"customer_id": sample["customer"].id, "event_type_id": sample["event_type"].id, "event_date": SOON,
          "guest_count": 150, "budget": 500000, "source": "Phone", "status": "New", "notes": ""}),
        ("/venues/", "/venues", Venue, "capacity", 450,
         {"name": "Garden Marquee", "branch_id": 0, "location": "DHA", "capacity": 600, "base_price": 260000,
          "status": "Available", "has_ac": "y", "description": ""}),
        ("/vendors/", "/vendors", Vendor, "city", "Karachi",
         {"name": "Royal Florists", "contact_person": "Kamran", "phone": "0300-7654321", "email": "",
          "city": "Lahore", "address": "", "is_active": "y"}),
        ("/staff/", "/staff", Staff, "designation", "Manager",
         {"name": "Ayesha Khan", "designation": "Waiter Lead", "phone": "0300-4040404", "email": "",
          "daily_wage": 2500, "joined_on": TODAY, "status": "Active", "branch_id": 0, "user_id": 0}),
        ("/tasks/", "/tasks", Task, "priority", "High",
         {"title": "Print seating plan", "booking_id": 0, "assigned_to_id": 0, "due_date": SOON,
          "priority": "Low", "status": "To Do", "description": ""}),
        ("/expenses/", "/expenses", Expense, "amount", 9000.0,
         {"category": "Transport", "description": "Fuel", "amount": 5000, "expense_date": TODAY, "status": "Paid",
          "vendor_id": 0, "booking_id": 0, "branch_id": 0}),
        ("/packages/", "/packages", Package, "price", 99000.0,
         {"name": "Birthday Fun", "event_type_id": 0, "price": 120000, "max_guests": 100, "is_active": "y", "description": ""}),
        ("/menus/", "/menus", Menu, "price_per_head", 1500.0,
         {"name": "Hi-Tea", "cuisine": "Mixed", "price_per_head": 1200, "is_active": "y", "description": ""}),
        ("/services/", "/services", Service, "unit_price", 40000.0,
         {"name": "DJ Night", "category": "Sound & Lighting", "unit_price": 50000, "unit": "per event",
          "is_active": "y", "description": ""}),
    ]


@pytest.mark.parametrize("index", range(9))
def test_module_crud(auth_client, sample, index):
    list_url, prefix, model, field, new_value, data = cases(sample)[index]
    before = db.session.scalar(db.select(db.func.count(model.id)))

    # CREATE  (POST → redirect)
    response = auth_client.post(f"{prefix}/create", data=data)
    assert response.status_code == 302, response.data[:2000]
    record = db.session.scalars(db.select(model).order_by(model.id.desc())).first()
    assert db.session.scalar(db.select(db.func.count(model.id))) == before + 1

    # READ  (list + detail)
    assert auth_client.get(list_url).status_code == 200
    detail = f"{prefix}/{record.id}"
    if model is not TransportTrip:
        assert auth_client.get(detail).status_code == 200

    # UPDATE
    response = auth_client.post(f"{prefix}/{record.id}/edit", data={**data, field: new_value})
    assert response.status_code == 302
    db.session.refresh(record)
    assert getattr(record, field) == new_value

    # DELETE  (POST only)
    assert auth_client.get(f"{prefix}/{record.id}/delete").status_code == 405
    assert auth_client.post(f"{prefix}/{record.id}/delete").status_code == 302
    assert db.session.get(model, record.id) is None


@pytest.mark.parametrize("index", range(9))
def test_module_rejects_empty_form(auth_client, sample, index):
    _list_url, prefix, model, *_ = cases(sample)[index]
    before = db.session.scalar(db.select(db.func.count(model.id)))
    response = auth_client.post(f"{prefix}/create", data={})
    assert response.status_code == 200 and b"is-invalid" in response.data
    assert db.session.scalar(db.select(db.func.count(model.id))) == before


def test_transport_trip_crud(auth_client, sample):
    data = {"booking_id": 0, "driver_id": sample["staff"].id, "vehicle": "Shehzore", "origin": "Store",
            "destination": "Hall", "trip_date": SOON, "status": "Planned"}
    auth_client.post("/transport/create", data=data)
    trip = db.session.scalar(db.select(TransportTrip))
    auth_client.post(f"/transport/{trip.id}/edit", data={**data, "status": "Delivered"})
    assert trip.status == "Delivered"
    auth_client.post(f"/transport/{trip.id}/delete")
    assert db.session.scalar(db.select(db.func.count(TransportTrip.id))) == 0


def test_inquiry_follow_up_and_conversion(auth_client, sample):
    auth_client.post("/inquiries/create", data=cases(sample)[0][5])
    inquiry = db.session.scalar(db.select(Inquiry))
    auth_client.post(f"/inquiries/{inquiry.id}/follow-ups", data={"follow_up_date": TODAY, "method": "Call",
                                                                  "outcome": "Interested", "next_action_date": ""})
    assert inquiry.status == "Contacted" and len(inquiry.follow_ups) == 1
    bad = auth_client.post(f"/inquiries/{inquiry.id}/follow-ups", data={"follow_up_date": TODAY, "method": "Call", "outcome": "x",
                           "next_action_date": (date.today() - timedelta(days=3)).isoformat()}, follow_redirects=True)
    assert b"Next action date cannot be before the follow-up date." in bad.data
    response = auth_client.post(f"/inquiries/{inquiry.id}/convert")
    assert response.status_code == 302 and inquiry.status == "Quoted"
    assert inquiry.quotations[0].guest_count == 150
    assert db.session.scalar(db.select(db.func.count(FollowUp.id))) == 1


def test_package_and_menu_child_items(auth_client, sample):
    auth_client.post("/packages/create", data=cases(sample)[6][5])
    package = db.session.scalar(db.select(Package))
    auth_client.post(f"/packages/{package.id}/items", data={"service_id": sample["service"].id, "quantity": 1})
    assert package.services_value == 60000
    auth_client.post(f"/packages/{package.id}/items/{package.items[0].id}/delete")
    assert db.session.scalar(db.select(db.func.count(PackageItem.id))) == 0
    auth_client.post("/menus/create", data=cases(sample)[7][5])
    menu = db.session.scalar(db.select(Menu))
    auth_client.post(f"/menus/{menu.id}/items", data={"name": "Biryani", "course": "Main Course"})
    auth_client.post(f"/menus/{menu.id}/items", data={"name": "biryani", "course": "Main Course"})   # duplicate ignored
    assert db.session.scalar(db.select(db.func.count(MenuItem.id))) == 1


def test_vendor_service_link(auth_client, sample):
    auth_client.post("/vendors/create", data=cases(sample)[2][5])
    vendor = db.session.scalar(db.select(Vendor))
    auth_client.post(f"/vendors/{vendor.id}/services", data={"service_id": sample["service"].id, "rate": 45000})
    assert vendor.services[0].service.name == "Photography"
    assert sample["service"].vendor_services[0].vendor == vendor            # navigable both ways
    auth_client.post(f"/vendors/{vendor.id}/services/{vendor.services[0].id}/delete")
    assert db.session.scalar(db.select(db.func.count(VendorService.id))) == 0


def test_task_toggle_complete(auth_client, sample):
    auth_client.post("/tasks/create", data=cases(sample)[4][5])
    task = db.session.scalar(db.select(Task))
    auth_client.post(f"/tasks/{task.id}/complete")
    assert task.status == "Done"


@pytest.mark.parametrize("kind, model, data", [
    ("branches", Branch, {"name": "Islamabad Office", "city": "Islamabad", "address": "", "phone": "", "is_active": "y"}),
    ("event-types", EventType, {"name": "Mehndi", "description": ""}),
    ("inventory-categories", InventoryCategory, {"name": "Lighting", "description": ""}),
])
def test_settings_master_data_crud(auth_client, kind, model, data):
    auth_client.post(f"/settings/{kind}/create", data=data)
    record = db.session.scalar(db.select(model).where(model.name == data["name"]))
    assert record is not None
    assert b"already exists" in auth_client.post(f"/settings/{kind}/create", data=data).data
    auth_client.post(f"/settings/{kind}/{record.id}/edit", data={**data, "name": data["name"] + " 2"})
    assert record.name == data["name"] + " 2"
    auth_client.post(f"/settings/{kind}/{record.id}/delete")
    assert db.session.get(model, record.id) is None
    assert auth_client.get("/settings/unknown-kind/").status_code == 404


def test_reports_show_database_totals(auth_client, sample):
    db.session.add(Expense(category="Utilities", description="Electricity", amount=65000, expense_date=date.today(), status="Paid"))
    db.session.commit()
    page = auth_client.get("/reports/")
    assert page.status_code == 200 and b"Utilities" in page.data and b"PKR 65,000" in page.data
    csv = auth_client.get("/reports/export/bookings.csv")
    assert csv.mimetype == "text/csv" and b"Reference,Title" in csv.data
