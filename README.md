# EventPro — Event Management System (Flask)

A web application for an event-management business: customers, inquiries, quotations, venue bookings,
catering, decoration, staff, inventory, rentals, purchasing, invoices, payments, expenses and reports.

Built for **Web Engineering (CSE601330)** to the official *Flask Project Rubric* (Weeks 5–8: routing,
templates, SQLAlchemy CRUD, forms & sessions).

---

## 1. Objectives

| Objective | Where it is demonstrated |
|---|---|
| Flask routing & view functions | 21 blueprints, 171 routes in `app/routes/` |
| Jinja2 templates with inheritance | `base.html` → `layouts/app.html` → pages; macros in `_macros.html` |
| SQLAlchemy database with ≥ 40 related tables | **47 tables**, 77 foreign keys, 142 ORM relationships (`app/models/`) |
| Full CRUD | Create / read / update / delete for every module **and every child record** (items, payments, contacts …), all stored in SQLite |
| Server-side validation | Flask-WTF forms in `app/forms/` with custom business-rule validators |
| Cookies & sessions | Flask-Login session, “remember me” cookie, rows-per-page cookie, recently-viewed events in the session |
| Flash messages & Post-Redirect-Get | Every successful POST calls `flash()` then `redirect()` |
| Testing | 164 pytest tests in `tests/` |

## 2. Main features

- **Dashboard**: live totals (events, customers, revenue, pending tasks), 7-day revenue chart, upcoming events, low stock, recently viewed.
- **Customers & contacts**, **Inquiries & follow-ups**. An inquiry converts into a draft quotation.
- **Quotations** with line items, discount and tax. Choosing a package copies its services. Approved quotations are locked and can be converted into a booking.
- **Event bookings**: venue, date and time with checks for capacity, past dates and double-booking. Each booking also has a run-sheet, services, staff assignments (no overlapping shifts), catering orders and decoration designs. There is also a monthly calendar and a CSV export.
- **Venues** with maintenance/setup holds. **Packages**, **Services**, **Catering menus** with dishes.
- **Inventory**: stock changes only through movements (IN / OUT / RETURN / DAMAGE), and stock can never go negative. **Rental orders** follow the steps reserve → dispatch → return → close, moving stock automatically.
- **Purchasing**: purchase request → purchase order → goods receipt (adds stock) → supplier bill. **Vendors** with the services they supply.
- **Billing**: invoices generated from a booking, payments, and automatic paid amount, balance and status. **Expenses**. **Daily cash closing** (cash in and cash out are calculated from the database).
- **Reports**: figures aggregated with SQL (SUM / COUNT / GROUP BY) and a monthly revenue-vs-expenses chart.
- **Settings** (admin only): branches, event types and inventory categories; roles and permissions; user access; activity log.

## 3. Technology stack

Python 3 · Flask 3.1 · Flask-SQLAlchemy 3.1 (SQLAlchemy 2) · Flask-Migrate (Alembic) · Flask-WTF / WTForms ·
Flask-Login · Werkzeug password hashing · SQLite · Jinja2 · Bootstrap 5.3 · Bootstrap Icons · Chart.js · pytest.

> Bootstrap, the icons, Chart.js and the Inter font load from public CDNs, so the pages need an internet connection to look styled. The app itself works offline.

## 4. Folder structure

```
event system/
├── app/
│   ├── __init__.py        # application factory: create_app()
│   ├── extensions.py      # db, migrate, csrf, login_manager
│   ├── utils.py           # fill_model, save, edit_record, safe_delete, paginate, permission_required
│   ├── cli.py             # flask seed / schema-report / create-admin
│   ├── models/            # 47 SQLAlchemy models in 11 files (auth, core, customers, venues, events,
│   │                      #   sales, catering, purchasing, inventory, staff, finance)
│   ├── forms/             # Flask-WTF forms + validators
│   ├── routes/            # 21 blueprints
│   ├── templates/         # base.html, layouts/, _macros.html, shared/form.html, one folder per module
│   └── static/            # css/app.css, js/app.js, favicon.svg
├── migrations/            # Flask-Migrate / Alembic (initial migration creates all 47 tables)
├── tests/                 # pytest suite
├── instance/              # eventpro.db (SQLite file, created automatically)
├── legacy_prototype/      # original React/Vite design prototype (visual reference only)
├── config.py              # Development / Testing / Production configuration
├── run.py                 # entry point
├── requirements.txt
├── pytest.ini
├── SCHEMA_REPORT.md       # generated from the live database
└── UNIVERSITY_COMPLIANCE_REPORT.md
```

## 5. Installation and running (Windows commands; macOS/Linux equivalents shown)

1. **Install Python 3.10 or newer** from python.org. During setup, tick “Add Python to PATH”.
2. **Create and activate a virtual environment** in the project folder:
   ```bash
   python -m venv .venv
   .venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
   ```
3. **Install the dependencies**:
   ```bash
   pip install -r requirements.txt
   ```
4. **Optional environment variables**: copy `.env.example` to `.env` and set `SECRET_KEY`. Without a `.env`, development defaults are used.
5. **Create the database with the migrations**:
   ```bash
   flask --app run db upgrade
   ```
6. **Load the demo (seed) data**:
   ```bash
   flask --app run seed
   ```
   `flask --app run seed --reset` drops all data and reloads the demo set.
7. **Run the application**:
   ```bash
   flask --app run run               # or: python run.py
   ```
   Then open <http://127.0.0.1:5000>.

### Demo login credentials (local demonstration only)

| Role | Email | Password |
|---|---|---|
| Administrator (full access, including Settings) | `admin@example.com` | `Admin@123` |
| Event Manager | `manager@example.com` | `Manager@123` |
| Accountant | `accounts@example.com` | `Accounts@123` |

New users can also self-register at `/auth/register`. They receive the **Staff** role.

### Other useful commands

```bash
flask --app run schema-report      # inspects the database and rewrites SCHEMA_REPORT.md
flask --app run create-admin       # create your own administrator
flask --app run db migrate -m "…"  # after changing a model: generate a migration
flask --app run db upgrade         # apply migrations
```

## 6. Testing

```bash
python -m pytest            # 164 tests, about 85 seconds
python -m pytest -v tests/test_events.py
```

Each test builds a fresh app with an **in-memory** SQLite database, so tests never change `instance/eventpro.db`.
The migration and persistence tests use a temporary file database.

| File | What it covers |
|---|---|
| `test_app_and_database.py` | startup, ≥ 40 tables, no isolated tables, M:N relationships, cascades, unique constraints, migrations, persistence across restarts, 404 |
| `test_auth_and_sessions.py` | register, login/logout, hashing, session contents, HttpOnly/SameSite cookies, remember-me, unauthorised access to all modules, 403 for non-admins, open-redirect protection, per-page cookie, CSRF |
| `test_customers.py` | customer CRUD, search/filters, PRG + flash, duplicate/invalid email, phone format, contacts |
| `test_events.py` | booking CRUD, past date, time order, capacity, venue double-booking, staff shift clashes, catering/decoration, quotation → booking |
| `test_billing.py` | invoice CRUD, totals with discount and tax, partial/full payments, overpayment rejected, balance recalculation, cash closing, quotation totals |
| `test_inventory_purchasing.py` | items, stock movements, negative stock blocked, PR → PO → goods receipt → bill, rentals moving stock |
| `test_child_record_updates.py` | editing contacts, follow-ups, run-sheet, event services, staff assignments, quotation/invoice items, payments, cash closing, package/menu/vendor links, PO lines, bills, rental lines, venue holds; deleting users |
| `test_other_modules.py` | CRUD for inquiries, venues, vendors, staff, tasks, expenses, packages, menus, services, transport, settings; empty-form validation; reports |

## 7. How the database relationships work

The schema has 47 tables. **`event_bookings` is the hub**: each booking belongs to one customer, event type,
venue and (optionally) package and quotation. Many other tables point back to it.

- **One-to-many** (`db.ForeignKey` + `db.relationship(back_populates=…)`):
  Customer → Inquiries → FollowUps; Customer → EventBookings; Quotation → QuotationItems;
  Invoice → InvoiceItems and Payments; InventoryItem → StockMovements; PurchaseOrder → items, receipts, bills;
  Venue → VenueHolds; Branch → Venues, Staff, Customers, CashClosings.
- **Many-to-many through an association table** (`secondary=`):
  User ↔ Role (`user_roles`), Role ↔ Permission (`role_permissions`).
- **Many-to-many through an association object** (a link table with its own data such as a price or quantity):
  EventBooking ↔ Service (`event_services`), Package ↔ Service (`package_items`), Vendor ↔ Service (`vendor_services`),
  Staff ↔ EventBooking (`staff_assignments`), RentalOrder ↔ InventoryItem (`rental_order_items`),
  PurchaseOrder ↔ InventoryItem (`purchase_order_items`).
- **One-to-one**: EventBooking ↔ VenueHold (`uselist=False`), Staff ↔ User (unique `user_id`).
- **Cascades**: records owned by a parent are deleted with it (`cascade="all, delete-orphan"`), e.g. a booking's run-sheet and services.
  Records with financial or historical value block the delete instead. For example, a customer with bookings cannot be deleted:
  `safe_delete()` catches the `IntegrityError` and shows a message. SQLite foreign keys are switched on with `PRAGMA foreign_keys=ON`.
- **Constraints**: `nullable=False` for required columns, `unique=True` (emails, references, SKUs), composite unique constraints
  (e.g. one bill number per vendor) and `CheckConstraint`s (positive amounts, valid date ranges, stock ≥ 0).
- **Calculated values are not stored.** Invoice totals, paid amounts and balances are Python `@property` methods,
  so they cannot get out of sync with the line items and payments.

The full table, column and foreign-key listing is in **[SCHEMA_REPORT.md](SCHEMA_REPORT.md)**. It is generated by inspecting the real database.

## 8. Request flow example (useful for the viva)

`POST /customers/create` →
1. `@login_required` in the blueprint's `before_request` makes sure a user is logged in.
2. `CustomerForm()` reads the submitted data. `validate_on_submit()` runs the server-side validators: required fields, email format, `Unique(Customer, "email")`, and the phone regex.
3. If the form is valid, `fill_model()` copies the data into a `Customer` object and `save()` adds it, writes an `ActivityLog` row and commits.
4. `flash("Customer added successfully.")` followed by `redirect(url_for("customers.detail", id=…))` implements **Post-Redirect-Get**.
5. If the form is invalid, the same template is rendered again with the errors next to each field (status 200), and nothing is saved.

## 9. Acknowledgements

- The visual design follows the team's own Figma/React prototype (kept in `legacy_prototype/`) and the EventPro mock-up.
- **AI assistance:** parts of this code and documentation were produced with the help of an AI coding assistant (Claude).
  Check your university's academic-integrity policy and declare this as your instructor requires.
- Bootstrap, Bootstrap Icons and Chart.js are used under their MIT licences. The Flask-Migrate `migrations/` scaffold was generated by `flask db init`.
