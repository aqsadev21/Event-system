"""Import every model so SQLAlchemy (and Flask-Migrate) can discover all tables.

47 tables in total, grouped by business area:
  auth (6), core (3), customers (4), venues (2), events (3), sales (4),
  catering (4), purchasing (7), inventory (5), staff (4), finance (5)
"""
from app.models.auth import ActivityLog, Permission, Role, RolePermission, User, UserRole
from app.models.catering import CateringOrder, DecorationDesign, Menu, MenuItem
from app.models.core import Branch, EventType, Service
from app.models.customers import Customer, CustomerContact, FollowUp, Inquiry
from app.models.events import EventBooking, EventSchedule, EventService
from app.models.finance import CashClosing, Expense, Invoice, InvoiceItem, Payment
from app.models.inventory import (InventoryCategory, InventoryItem, RentalOrder,
                                  RentalOrderItem, StockMovement)
from app.models.purchasing import (GoodsReceipt, PurchaseOrder, PurchaseOrderItem,
                                   PurchaseRequest, SupplierBill, Vendor, VendorService)
from app.models.sales import Package, PackageItem, Quotation, QuotationItem
from app.models.staff import Staff, StaffAssignment, Task, TransportTrip
from app.models.venues import Venue, VenueHold

__all__ = [
    "ActivityLog", "Permission", "Role", "RolePermission", "User", "UserRole",
    "Branch", "EventType", "Service",
    "Customer", "CustomerContact", "FollowUp", "Inquiry",
    "Venue", "VenueHold",
    "EventBooking", "EventSchedule", "EventService",
    "Package", "PackageItem", "Quotation", "QuotationItem",
    "CateringOrder", "DecorationDesign", "Menu", "MenuItem",
    "GoodsReceipt", "PurchaseOrder", "PurchaseOrderItem", "PurchaseRequest", "SupplierBill", "Vendor", "VendorService",
    "InventoryCategory", "InventoryItem", "RentalOrder", "RentalOrderItem", "StockMovement",
    "Staff", "StaffAssignment", "Task", "TransportTrip",
    "CashClosing", "Expense", "Invoice", "InvoiceItem", "Payment",
]
