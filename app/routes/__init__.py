"""All blueprints, registered by ``create_app``."""
from app.routes import (auth, billing, catalog, customers, dashboard, events, expenses, inquiries, inventory,
                        purchasing, quotations, rentals, reports, settings, staff, vendors, venues)

ALL_BLUEPRINTS = [
    auth.bp, dashboard.bp, customers.bp, inquiries.bp, quotations.bp,
    catalog.services_bp, catalog.packages_bp, catalog.menus_bp,
    events.bp, venues.bp, staff.staff_bp, staff.tasks_bp, staff.transport_bp,
    inventory.bp, rentals.bp, purchasing.bp, vendors.bp,
    billing.bp, expenses.bp, reports.bp, settings.bp,
]
