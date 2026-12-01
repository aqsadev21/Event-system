"""Full CRUD for customers, including validation, flash messages and PRG."""
from app.extensions import db
from app.models import ActivityLog, Customer, CustomerContact, EventBooking
from tests.conftest import booking_data


def customer_data(**overrides):
    data = {"name": "Umar Farooq", "email": "umar@example.com", "phone": "0305-6677889", "city": "Multan",
            "branch_id": 0, "status": "Active", "address": "", "notes": ""}
    data.update(overrides)
    return data


def test_create_customer_redirects_and_flashes(auth_client):
    response = auth_client.post("/customers/create", data=customer_data())
    assert response.status_code == 302                                # Post-Redirect-Get
    customer = db.session.scalar(db.select(Customer).where(Customer.email == "umar@example.com"))
    assert customer is not None and customer.city == "Multan" and customer.branch_id is None
    page = auth_client.get(response.headers["Location"])
    assert b"Customer added successfully." in page.data                # flash message shown after redirect
    assert db.session.scalar(db.select(ActivityLog).where(ActivityLog.entity_type == "Customer"))


def test_list_and_search_customers(auth_client, sample):
    auth_client.post("/customers/create", data=customer_data())
    page = auth_client.get("/customers/")
    assert b"Sara Khan" in page.data and b"Umar Farooq" in page.data
    filtered = auth_client.get("/customers/?q=umar")
    assert b"Umar Farooq" in filtered.data and b"Sara Khan" not in filtered.data
    by_city = auth_client.get("/customers/?city=Karachi")
    assert b"Ali Raza" in by_city.data and b"Sara Khan" not in by_city.data


def test_view_customer_detail(auth_client, sample):
    page = auth_client.get(f"/customers/{sample['customer'].id}")
    assert page.status_code == 200 and b"sara@example.com" in page.data


def test_update_customer(auth_client, sample):
    cid = sample["customer"].id
    response = auth_client.post(f"/customers/{cid}/edit", data=customer_data(name="Sara K. Khan", email="sara@example.com"))
    assert response.status_code == 302
    assert db.session.get(Customer, cid).name == "Sara K. Khan"


def test_update_keeps_own_email_but_rejects_another_customers(auth_client, sample):
    cid = sample["customer"].id
    response = auth_client.post(f"/customers/{cid}/edit", data=customer_data(email="ali@example.com"))
    assert response.status_code == 200 and b"A customer with this email already exists." in response.data


def test_delete_customer(auth_client, sample):
    cid = sample["other_customer"].id
    response = auth_client.post(f"/customers/{cid}/delete")
    assert response.status_code == 302
    assert db.session.get(Customer, cid) is None


def test_delete_is_post_only(auth_client, sample):
    assert auth_client.get(f"/customers/{sample['customer'].id}/delete").status_code == 405


def test_cannot_delete_customer_with_bookings(auth_client, sample):
    auth_client.post("/events/create", data=booking_data(sample))
    cid = sample["customer"].id
    response = auth_client.post(f"/customers/{cid}/delete", follow_redirects=True)
    assert b"other records still depend on it" in response.data
    assert db.session.get(Customer, cid) is not None
    assert db.session.scalar(db.select(db.func.count(EventBooking.id))) == 1


def test_customer_validation_errors(auth_client, sample):
    cases = [
        (customer_data(email="bad-email"), b"Enter a valid email address."),
        (customer_data(email="sara@example.com"), b"A customer with this email already exists."),
        (customer_data(name=""), b"This field is required."),
        (customer_data(phone="abc"), b"Enter a valid phone number"),
        (customer_data(branch_id=999), b"Not a valid choice"),
    ]
    for data, message in cases:
        response = auth_client.post("/customers/create", data=data)
        assert response.status_code == 200 and message in response.data, message
    assert db.session.scalar(db.select(db.func.count(Customer.id))) == 2      # nothing new saved


def test_email_is_normalised_to_lowercase(auth_client):
    auth_client.post("/customers/create", data=customer_data(email="  UMAR@Example.COM "))
    assert db.session.scalar(db.select(Customer).where(Customer.email == "umar@example.com"))


def test_add_and_delete_contact(auth_client, sample):
    cid = sample["customer"].id
    auth_client.post(f"/customers/{cid}/contacts", data={"name": "Ahmed Khan", "relation": "Father", "phone": "0300-1112223"})
    contact = db.session.scalar(db.select(CustomerContact))
    assert contact.customer_id == cid
    auth_client.post(f"/customers/{cid}/contacts/{contact.id}/delete")
    assert db.session.scalar(db.select(db.func.count(CustomerContact.id))) == 0


def test_invalid_contact_is_flashed_after_redirect(auth_client, sample):
    cid = sample["customer"].id
    response = auth_client.post(f"/customers/{cid}/contacts", data={"name": "", "relation": "", "phone": "x"},
                                follow_redirects=True)
    assert b"Contact name: This field is required." in response.data


def test_customer_create_and_edit_use_their_own_templates(auth_client, sample):
    """customers/create.html and customers/edit.html extend shared/form.html (template inheritance)."""
    create_page = auth_client.get("/customers/create")
    assert b"Fields marked" in create_page.data and b'name="email"' in create_page.data
    edit_page = auth_client.get(f"/customers/{sample['customer'].id}/edit")
    assert b"Customer since" in edit_page.data and b"sara@example.com" in edit_page.data
