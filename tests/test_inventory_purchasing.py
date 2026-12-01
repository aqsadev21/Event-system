"""Inventory items, stock movements, purchasing (PO -> receipt -> bill) and rentals."""
from datetime import date, timedelta

from app.extensions import db
from app.models import (InventoryItem, PurchaseOrder, PurchaseRequest, RentalOrder, StockMovement, SupplierBill, Vendor)


def item_data(sample, **overrides):
    data = {"sku": "tbl-001", "name": "Round Table", "category_id": sample["category"].id, "unit": "pcs",
            "reorder_level": 5, "unit_cost": 12000, "rental_rate": 400, "is_rentable": "y", "opening_stock": 20}
    data.update(overrides)
    return data


def move(client, item, movement_type, quantity):
    return client.post("/inventory/movements/create", data={"item_id": item.id, "movement_type": movement_type,
                                                             "quantity": quantity, "booking_id": 0, "reference": "test"})


def test_inventory_item_crud_with_opening_stock(auth_client, sample):
    assert auth_client.post("/inventory/create", data=item_data(sample)).status_code == 302
    item = db.session.scalar(db.select(InventoryItem).where(InventoryItem.sku == "TBL-001"))   # SKU upper-cased
    assert item.quantity_on_hand == 20 and len(item.movements) == 1
    assert b"Round Table" in auth_client.get("/inventory/").data
    auth_client.post(f"/inventory/{item.id}/edit", data=item_data(sample, sku="TBL-001", name="Round Table (8 seat)"))
    assert db.session.get(InventoryItem, item.id).name == "Round Table (8 seat)"
    auth_client.post(f"/inventory/{item.id}/delete")
    assert db.session.get(InventoryItem, item.id) is None


def test_duplicate_sku_rejected(auth_client, sample):
    response = auth_client.post("/inventory/create", data=item_data(sample, sku="chr-001"))
    assert b"This SKU is already used." in response.data


def test_stock_movements_update_quantity(auth_client, sample):
    item = sample["item"]                                     # starts with 100
    move(auth_client, item, "OUT", 30)
    move(auth_client, item, "RETURN", 25)
    move(auth_client, item, "DAMAGE", 5)
    move(auth_client, item, "IN", 10)
    assert db.session.get(InventoryItem, item.id).quantity_on_hand == 100
    assert db.session.scalar(db.select(db.func.count(StockMovement.id))) == 4


def test_stock_cannot_go_negative(auth_client, sample):
    response = move(auth_client, sample["item"], "OUT", 500)
    assert response.status_code == 302
    assert b"Only 100 pcs of Banquet Chair in stock." in auth_client.get("/inventory/movements").data
    assert db.session.get(InventoryItem, sample["item"].id).quantity_on_hand == 100


def test_low_stock_filter(auth_client, sample):
    move(auth_client, sample["item"], "OUT", 95)
    assert b"Banquet Chair" in auth_client.get("/inventory/?stock=low").data
    assert b"Banquet Chair" not in auth_client.get("/inventory/?stock=in").data


def test_purchase_flow_request_order_receipt_bill(auth_client, sample):
    vendor = Vendor(name="Crockery House", contact_person="Naveed", phone="0312-1239876", city="Lahore")
    db.session.add(vendor)
    db.session.commit()
    item = sample["item"]
    auth_client.post("/purchasing/requests/create", data={"item_id": item.id, "quantity": 50, "reason": "Low stock", "status": "Approved"})
    pr = db.session.scalar(db.select(PurchaseRequest))
    assert pr.reference == "PR-0001"
    auth_client.post("/purchasing/orders/create", data={"vendor_id": vendor.id, "purchase_request_id": pr.id,
                                                       "order_date": date.today().isoformat(), "expected_date": "",
                                                       "status": "Ordered", "notes": ""})
    po = db.session.scalar(db.select(PurchaseOrder))
    assert pr.status == "Ordered" and len(po.items) == 1 and po.items[0].quantity == 50
    early_bill = auth_client.post(f"/purchasing/orders/{po.id}/bills", data={"bill_number": "B-1", "bill_date": date.today().isoformat(),
                                  "due_date": date.today().isoformat(), "amount": 1000, "status": "Unpaid"}, follow_redirects=True)
    assert b"Record the goods receipt before" in early_bill.data
    auth_client.post(f"/purchasing/orders/{po.id}/receive", data={"received_date": date.today().isoformat(), "notes": ""})
    assert po.status == "Received"
    assert db.session.get(InventoryItem, item.id).quantity_on_hand == 150
    bill = {"bill_number": "B-1", "bill_date": date.today().isoformat(),
            "due_date": (date.today() + timedelta(days=15)).isoformat(), "amount": po.total, "status": "Unpaid"}
    auth_client.post(f"/purchasing/orders/{po.id}/bills", data=bill)
    duplicate = auth_client.post(f"/purchasing/orders/{po.id}/bills", data=bill, follow_redirects=True)
    assert b"already been recorded" in duplicate.data
    assert vendor.outstanding == po.total
    saved = db.session.scalar(db.select(SupplierBill))
    auth_client.post(f"/purchasing/bills/{saved.id}/toggle-paid")
    assert saved.status == "Paid" and vendor.outstanding == 0
    blocked = auth_client.post(f"/purchasing/orders/{po.id}/delete", follow_redirects=True)
    assert b"cannot be deleted" in blocked.data


def test_purchase_order_crud(auth_client, sample):
    vendor = Vendor(name="Lahore Lights", contact_person="Ali", phone="0300-1234567", city="Lahore")
    db.session.add(vendor)
    db.session.commit()
    data = {"vendor_id": vendor.id, "purchase_request_id": 0, "order_date": date.today().isoformat(),
            "expected_date": (date.today() - timedelta(days=3)).isoformat(), "status": "Draft", "notes": ""}
    assert b"Expected date cannot be before the order date." in auth_client.post("/purchasing/orders/create", data=data).data
    data["expected_date"] = ""
    auth_client.post("/purchasing/orders/create", data=data)
    po = db.session.scalar(db.select(PurchaseOrder))
    auth_client.post(f"/purchasing/orders/{po.id}/items", data={"item_id": sample["item"].id, "quantity": 10, "unit_cost": 3000})
    assert po.total == 30000
    auth_client.post(f"/purchasing/orders/{po.id}/edit", data={**data, "notes": "Urgent"})
    assert po.notes == "Urgent"
    auth_client.post(f"/purchasing/orders/{po.id}/delete")
    assert db.session.scalar(db.select(db.func.count(PurchaseOrder.id))) == 0


def test_rental_order_dispatch_and_return_moves_stock(auth_client, sample):
    data = {"customer_id": sample["customer"].id, "booking_id": 0, "start_date": date.today().isoformat(),
            "end_date": (date.today() + timedelta(days=1)).isoformat(), "deposit": 5000, "notes": ""}
    auth_client.post("/rentals/create", data=data)
    order = db.session.scalar(db.select(RentalOrder))
    auth_client.post(f"/rentals/{order.id}/items", data={"item_id": sample["item"].id, "quantity": 40})
    assert order.total == 40 * 60 * 2                         # qty × daily rate × days
    auth_client.post(f"/rentals/{order.id}/advance")
    assert order.status == "Dispatched" and sample["item"].quantity_on_hand == 60
    auth_client.post(f"/rentals/{order.id}/advance")
    assert order.status == "Returned" and sample["item"].quantity_on_hand == 100
    auth_client.post(f"/rentals/{order.id}/advance")
    assert order.status == "Closed"


def test_rental_dates_validated(auth_client, sample):
    data = {"customer_id": sample["customer"].id, "booking_id": 0, "start_date": date.today().isoformat(),
            "end_date": (date.today() - timedelta(days=2)).isoformat(), "deposit": 0, "notes": ""}
    assert b"End date cannot be before the start date." in auth_client.post("/rentals/create", data=data).data
