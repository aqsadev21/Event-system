# University Compliance Report — EventPro (Flask)

**Course:** Web Engineering (CSE601330) · **Rubric:** *Flask Project Rubric* (100 points)
**Verified on:** 1 Dec 2026, on Windows 11 with Python 3.15.0 and Flask 3.1.3

This report records what was **built and verified**. It does not predict a grade. Every “Pass” below is backed by
a command that was actually run or by a test in `tests/` that was actually executed.

---

## 1. Summary table

| Requirement | Expected | Actual (verified) | Status |
|---|---|---|---|
| Flask application | Runs | App factory `create_app()`. `flask --app run run` starts the server. A crawl of **342 pages** as the admin returned no errors | Pass |
| Project setup & structure (10) | venv, accurate `requirements.txt`, organised structure | `.venv`; `requirements.txt` produced by `pip freeze` from that venv; `app/` with `models/ forms/ routes/ templates/ static/`, application factory and blueprints | Pass |
| Routing (15) | Several routes, correct HTTP methods, converters, single-purpose views | **21 blueprints, 171 routes**; 117 routes use `<int:id>`, settings uses `<string:kind>`; deletes and logout are **POST-only** (a GET returns 405, which is tested); one action per view | Pass |
| Jinja2 (15) | `extends`/`block`, loops, conditionals, no duplicated layout | 3-level inheritance `base.html` → `layouts/app.html` / `layouts/auth.html` → pages; **49 of 52** templates use `{% extends %}`; all create/edit pages share **one** form template `shared/form.html`; reusable macros (`_macros.html`); sidebar built with a loop; `{% include %}`, `groupby` and `{% call %}` used | Pass |
| Database tables | **≥ 40** related tables | **47 tables**, 77 foreign keys, 142 ORM relationships (from `flask schema-report`, which inspects the live database). A test checks that every table has a primary key and that no table is isolated | Pass |
| SQLAlchemy CRUD (20) | All four operations, working across the schema | Create / read / update / delete for all 15 required modules, transport, settings master data **and every user-editable child table**. See section 3 | Pass |
| Validation (15) | Server-side, beyond HTML5 | Flask-WTF validators run on the server. Forms are rendered with `novalidate`, so browser checks cannot hide this. Tests post invalid data straight to the server | Pass |
| Sessions & cookies (15) | Used appropriately | Flask-Login session (new session on login, `session.permanent`, 8-hour lifetime); HttpOnly + SameSite=Lax session cookie; “remember me” cookie (14 days, HttpOnly); `per_page` preference cookie; recently viewed events stored in `session`; CSRF tokens on every form | Pass |
| Flash + Post-Redirect-Get | Applied where relevant | Every successful POST calls `flash()` then `redirect()`. Tests assert the 302 response and the message on the next page | Pass |
| Code organisation (10) | Readable, no significant duplication | Models split into 11 files by area. Shared helpers (`fill_model`, `save`, `safe_delete`, `paginate`) keep views short. One form template, one generic master-data CRUD | Pass |
| Functionality & testing (10) | Works end to end | `python -m pytest`: **164 passed** (see section 4) | Pass |
| Documentation (5) | README covering purpose, setup, env vars, seed data | `README.md` covers purpose, install, venv, dependencies, migrations, seed data, run, demo logins, tests, relationships. Also `.env.example` and `SCHEMA_REPORT.md` | Pass |

## 2. Database evidence

- `flask --app run db upgrade` on an empty database creates all **47** tables. The test `test_migrations_create_all_tables` checks this.
- `SCHEMA_REPORT.md`: **Total tables: 47 · Foreign keys: 77 · ORM relationships: 142**.
- Tables by area: auth 6 (users, roles, permissions, user_roles, role_permissions, activity_logs) · core 3 (branches,
  event_types, services) · customers 4 · venues 2 · events 3 · sales 4 · catering 4 · purchasing 7 · inventory 5 ·
  staff 4 · finance 5.
- Relationship types used: one-to-many, many-to-many via `secondary` (2), many-to-many via association objects (6),
  one-to-one (2), cascades, unique constraints, composite unique constraints and check constraints.
- Persistence: `test_data_persists_across_app_restarts` saves a record with one app instance and reads it back from a second instance that uses the same database file.

## 3. CRUD implementation summary

| Module | Create | Read (list + detail) | Update | Delete | Child records |
|---|---|---|---|---|---|
| Customers | ✓ | ✓ search, status and city filters | ✓ | ✓ (blocked if bookings exist) | contacts |
| Inquiries | ✓ | ✓ | ✓ | ✓ | follow-ups; convert → quotation |
| Venues | ✓ | ✓ | ✓ | ✓ | maintenance/setup holds |
| Event bookings | ✓ | ✓ + calendar + CSV | ✓ + status | ✓ (cascades) | run-sheet, services, staff, catering, decoration |
| Quotations | ✓ | ✓ | ✓ | ✓ | line items (locked once approved) |
| Packages | ✓ | ✓ | ✓ | ✓ | included services |
| Menus | ✓ | ✓ | ✓ | ✓ | dishes |
| Services | ✓ | ✓ | ✓ | ✓ | — |
| Vendors | ✓ | ✓ | ✓ | ✓ | services supplied |
| Inventory items | ✓ | ✓ | ✓ | ✓ | stock movements |
| Purchase orders | ✓ | ✓ | ✓ | ✓ | lines, goods receipt, supplier bills |
| Staff | ✓ | ✓ | ✓ | ✓ | assignments (via events) |
| Tasks | ✓ | ✓ | ✓ + toggle done | ✓ | — |
| Invoices | ✓ (optionally from a booking) | ✓ | ✓ | ✓ (blocked if payments exist) | items, payments |
| Expenses | ✓ | ✓ | ✓ | ✓ | — |
| Also | rental orders, purchase requests, transport trips, cash closings, branches, event types, inventory categories, roles, user access | | | | |

**Child records (all four operations).** Contacts, follow-ups, run-sheet items, event services, staff assignments,
catering orders, decoration designs, quotation items, invoice items, payments, package services, menu dishes,
vendor services, purchase-order lines, supplier bills, rental lines, venue holds, cash closings and purchase requests
can each be created, listed, **edited** and deleted. Edits apply the same business rules as creation; for example an invoice
total can never fall below the amount already paid, and approved quotations stay locked.

**Tables that are intentionally not freely editable** (an examiner may ask why):
- `stock_movements` and `activity_logs` are **audit ledgers**. Rows are only ever added; changing history would make stock
  levels and the audit trail untrustworthy. Mistakes are corrected with a new opposite movement.
- `goods_receipts` is created once when goods arrive; it adds stock, so it is a ledger entry as well.
- `permissions` are fixed codes the program checks (e.g. `manage_settings`); they are assigned to roles through the role form.
- `user_roles` / `role_permissions` are association tables, updated through the user-access and role forms.
- Users are deactivated or deleted by an administrator; a user cannot delete their own account.

Every form writes to the database. No button only shows an alert, and no list is filled from hard-coded arrays.
The dashboard and reports are calculated with SQL aggregates.

## 4. Test execution results

Command: `python -m pytest` (run on 1 Dec 2026)

```
164 passed in 86.40s
```

| File | Tests |
|---|---:|
| test_app_and_database.py | 11 |
| test_auth_and_sessions.py | 61 |
| test_billing.py | 11 |
| test_child_record_updates.py | 12 |
| test_customers.py | 13 |
| test_events.py | 20 |
| test_inventory_purchasing.py | 9 |
| test_other_modules.py | 27 |
| **Total** | **164** |

These cover all 15 items listed in the brief: startup, database initialisation, migrations, the 40+ table count, relationships,
customer/event/invoice CRUD, authentication, sessions, server-side validation, unauthorised access, invalid
submissions, payment calculations and persistence.

## 5. Examples of server-side validation

| Rule | Where |
|---|---|
| Required fields, length, email format, phone pattern | all forms |
| Duplicate email / name / SKU / bill number rejected | `Unique` validator (`forms/common.py`), `SupplierBillForm` |
| Foreign key must point to a real row; inquiry or event must belong to the selected customer | `ExistsIn`, `validate_inquiry_id`, `validate_booking_id` |
| Event date not in the past; end time after start time | `BookingForm` |
| Guest count ≤ venue capacity; venue not double-booked; venue not under maintenance | `BookingForm.validate()` |
| A staff member cannot have overlapping shifts on the same day | `AssignmentForm.validate_staff_id` |
| Payment > 0, ≤ outstanding balance, not dated in the future | `PaymentForm` |
| Stock can never go below zero | `StockMovementForm`, `InventoryItem.record_movement()` |
| Date ranges (due ≥ issue, end ≥ start, expected ≥ ordered) | invoice, rental, PO and bill forms |
| Password at least 8 characters with letters and numbers; confirmation must match | `RegisterForm` |

## 6. Remaining issues and limitations (honest list)

1. **SQLite, single site.** This is suitable for a demonstration, not for many concurrent users. Reference numbers (`EV-0001` …) use `MAX(id)+1`, which assumes a single writer.
2. **Money uses `Float` columns**, rounded to 2 decimals. A production system would use `Numeric`/`Decimal`.
3. **Styling needs internet access.** Bootstrap, the icons, Chart.js and the font load from CDNs. Without internet the pages still work but look unstyled.
4. **Permissions are coarse.** Only the Settings area is restricted, using the `manage_settings` permission. Other modules are open to any logged-in user. The other permission codes are seeded and shown, but not enforced per module.
5. Time stamps use the server's local time, which is fine for a single-site business.
6. **Academic integrity:** the rubric asks that reused code be acknowledged. This code was produced with an AI
   assistant, so declare that according to your university's policy (a note is already in the README).
7. The original React prototype (`legacy_prototype/`) is kept as a design reference only. It is not part of the running app.

## 7. Incomplete requirements

None of the rubric's mandatory items are known to be incomplete. Points 1–4 above are design limits of a BS-level demo, not missing rubric features.
