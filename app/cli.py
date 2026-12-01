"""Custom ``flask`` commands:

    flask seed            -> load demo data (roles, admin user, customers, events …)
    flask schema-report   -> inspect the live database and write SCHEMA_REPORT.md
    flask create-admin    -> create an administrator account interactively
"""
import os
from datetime import date, datetime, time, timedelta

import click
from sqlalchemy import inspect

from app.extensions import db
from app.models import (Branch, CateringOrder, Customer, CustomerContact, DecorationDesign, EventBooking,
                        EventSchedule, EventService, EventType, Expense, FollowUp, InventoryCategory, InventoryItem,
                        Inquiry, Invoice, InvoiceItem, Menu, MenuItem, Package, PackageItem, Payment, Permission,
                        PurchaseOrder, PurchaseOrderItem, PurchaseRequest, Quotation, QuotationItem, RentalOrder,
                        RentalOrderItem, Role, Service, Staff, StaffAssignment, Task, TransportTrip, User, Vendor,
                        VendorService, Venue, VenueHold)

PERMISSIONS = {
    "manage_settings": "Manage users, roles and master data",
    "manage_bookings": "Create and edit event bookings",
    "manage_finance": "Invoices, payments, expenses and cash closing",
    "manage_inventory": "Inventory, rentals and purchasing",
    "view_reports": "View reports and dashboards",
}
ROLES = {
    "Administrator": ("Full access to every module", list(PERMISSIONS)),
    "Event Manager": ("Events, staff, tasks and calendar", ["manage_bookings", "view_reports"]),
    "Accountant": ("Billing, expenses and cash closing", ["manage_finance", "view_reports"]),
    "Staff": ("Day-to-day operations", ["manage_bookings"]),
}
DEMO_ADMIN = ("admin@example.com", "Admin@123")


def register_cli(app):
    app.cli.add_command(seed)
    app.cli.add_command(schema_report)
    app.cli.add_command(create_admin)


@click.command("create-admin")
@click.option("--name", prompt=True)
@click.option("--email", prompt=True)
@click.password_option()
def create_admin(name, email, password):
    """Create an administrator account."""
    seed_roles()
    if db.session.scalar(db.select(User).where(User.email == email.lower())):
        raise click.ClickException("A user with that email already exists.")
    user = User(name=name, email=email.lower())
    user.set_password(password)
    user.roles.append(db.session.scalar(db.select(Role).where(Role.name == "Administrator")))
    db.session.add(user)
    db.session.commit()
    click.echo(f"Administrator {email} created.")


def seed_roles():
    """Idempotent: creates permissions and roles if they are missing."""
    perms = {}
    for code, description in PERMISSIONS.items():
        perms[code] = db.session.scalar(db.select(Permission).where(Permission.code == code)) or \
            Permission(code=code, description=description)
        db.session.add(perms[code])
    for name, (description, codes) in ROLES.items():
        role = db.session.scalar(db.select(Role).where(Role.name == name)) or Role(name=name, description=description)
        role.permissions = [perms[c] for c in codes]
        db.session.add(role)
    db.session.commit()


@click.command("seed")
@click.option("--reset", is_flag=True, help="Drop and recreate every table first (development only).")
def seed(reset):
    """Load demo data so every page has something to show."""
    if reset:
        db.drop_all()
        db.create_all()
    elif "users" not in inspect(db.engine).get_table_names():
        raise click.ClickException("The database has no tables yet. Run `flask db upgrade` first.")
    if db.session.scalar(db.select(User).where(User.email == DEMO_ADMIN[0])):
        click.echo("Demo data already present — use `flask seed --reset` to start again.")
        return
    seed_roles()
    with db.session.no_autoflush:      # build the whole object graph, then flush once
        seed_demo_data()
    click.echo(f"Demo data loaded. Log in with {DEMO_ADMIN[0]} / {DEMO_ADMIN[1]}")


def role(name):
    return db.session.scalar(db.select(Role).where(Role.name == name))


def seed_demo_data():  # noqa: C901 — a long but linear list of demo records
    today = date.today()
    add = db.session.add_all

    # --- branches, users -----------------------------------------------------------------
    lahore = Branch(name="Lahore Main", city="Lahore", address="Main Boulevard, Gulberg III", phone="042-35761234")
    dha = Branch(name="DHA Marquee", city="Lahore", address="Phase 6, DHA", phone="042-37181234")
    isb = Branch(name="Islamabad Office", city="Islamabad", address="F-7 Markaz", phone="051-2654321")
    add([lahore, dha, isb])

    def make_user(name, email, password, role_name, branch):
        user = User(name=name, email=email, branch=branch)
        user.set_password(password)
        user.roles.append(role(role_name))
        return user

    admin = make_user("Admin Smith", DEMO_ADMIN[0], DEMO_ADMIN[1], "Administrator", lahore)
    manager = make_user("Sarah Raza", "manager@example.com", "Manager@123", "Event Manager", lahore)
    accountant = make_user("Imran Qureshi", "accounts@example.com", "Accounts@123", "Accountant", lahore)
    add([admin, manager, accountant])

    # --- master data ---------------------------------------------------------------------
    wedding, corporate, birthday, mehndi, conference = types = [
        EventType(name="Wedding", description="Baraat, walima and nikkah ceremonies"),
        EventType(name="Corporate", description="Dinners, launches and annual events"),
        EventType(name="Birthday", description="Birthday parties of all sizes"),
        EventType(name="Mehndi", description="Mehndi and dholki functions"),
        EventType(name="Conference", description="Seminars and conferences"),
    ]
    add(types)
    svc = {name: Service(name=name, category=cat, unit_price=price, unit=unit, description=desc) for name, cat, price, unit, desc in [
        ("Stage Decoration", "Decoration", 120000, "per event", "Floral stage with backdrop and lighting"),
        ("Floral Entrance", "Decoration", 45000, "per event", "Fresh flower entrance arch"),
        ("Photography", "Photography", 60000, "per event", "Two photographers, edited album"),
        ("Videography", "Photography", 75000, "per event", "Full HD video with highlights"),
        ("Sound System", "Sound & Lighting", 35000, "per event", "Speakers, mixer and wireless mics"),
        ("DJ Night", "Sound & Lighting", 50000, "per event", "DJ with lighting rig, 4 hours"),
        ("Valet Parking", "Transport", 20000, "per event", "Valet team of six"),
        ("Guest Transport", "Transport", 3500, "per hour", "Coaster with driver"),
        ("Welcome Drinks", "Catering", 150, "per guest", "Fresh juices and mocktails"),
    ]}
    add(svc.values())
    cats = {n: InventoryCategory(name=n, description=d) for n, d in [
        ("Furniture", "Chairs, tables and sofas"), ("Crockery", "Plates, glasses and cutlery"),
        ("Lighting", "Fairy lights, chandeliers and lamps"), ("Linen", "Table cloths and covers"),
        ("Catering Equipment", "Chafing dishes and serving equipment"),
    ]}
    add(cats.values())

    # --- venues --------------------------------------------------------------------------
    emerald = Venue(name="Emerald Hall", branch=lahore, location="Gulberg III, Lahore", capacity=350, base_price=180000,
                    description="Elegant indoor banquet hall with crystal chandeliers.")
    garden = Venue(name="Garden Marquee", branch=dha, location="DHA Phase 6, Lahore", capacity=600, base_price=260000,
                   description="Open-air marquee with landscaped lawns.")
    pearl = Venue(name="Pearl Banquet", branch=lahore, location="MM Alam Road, Lahore", capacity=220, base_price=145000,
                  has_parking=False, description="Intimate hall ideal for birthdays and mehndi.")
    crystal = Venue(name="Crystal Lawn", branch=isb, location="Park Road, Islamabad", capacity=800, base_price=320000,
                    has_ac=False, description="Large lawn for grand weddings.")
    add([emerald, garden, pearl, crystal])

    # --- customers & inquiries -----------------------------------------------------------
    customers = [Customer(name=n, email=e, phone=p, city=c, branch=lahore if c == "Lahore" else isb, status=s)
                 for n, e, p, c, s in [
                     ("Sara Khan", "sara@example.com", "0301-1234567", "Lahore", "Active"),
                     ("Ali Raza", "ali@example.com", "0302-9876543", "Karachi", "Active"),
                     ("Fahad Ahmed", "fahad@example.com", "0303-1122334", "Islamabad", "Active"),
                     ("Ayesha Malik", "ayesha@example.com", "0304-5566778", "Lahore", "Inactive"),
                     ("Umar Farooq", "umar@example.com", "0305-6677889", "Multan", "Active"),
                     ("Nexus Pakistan", "events@nexus.example.com", "042-111222333", "Lahore", "Active"),
                     ("Hassan & Maira", "hassan.maira@example.com", "0321-4455667", "Lahore", "Active"),
                     ("Vertex Textiles", "admin@vertex.example.com", "041-8765432", "Faisalabad", "Active"),
                 ]]
    sara, ali, fahad, ayesha, umar, nexus, hassan, vertex = customers
    add(customers)
    add([CustomerContact(customer=sara, name="Ahmed Khan", relation="Father", phone="0300-1112223"),
         CustomerContact(customer=nexus, name="Bilal Shah", relation="HR Manager", phone="0333-4445556",
                         email="bilal@nexus.example.com")])
    inq1 = Inquiry(customer=hassan, event_type=wedding, event_date=today + timedelta(days=45), guest_count=300,
                   budget=950000, source="Referral", status="Quoted", notes="Wants floral stage and live BBQ.")
    inq2 = Inquiry(customer=vertex, event_type=corporate, event_date=today + timedelta(days=70), guest_count=220,
                   budget=780000, source="Website", status="New", notes="Annual dinner with awards ceremony.")
    inq3 = Inquiry(customer=umar, event_type=birthday, event_date=today + timedelta(days=20), guest_count=60,
                   budget=180000, source="Phone", status="Contacted")
    add([inq1, inq2, inq3])
    add([FollowUp(inquiry=inq1, user=manager, follow_up_date=today - timedelta(days=3), method="Meeting",
                  outcome="Visited Emerald Hall, liked the stage options.", next_action_date=today + timedelta(days=2)),
         FollowUp(inquiry=inq3, user=manager, follow_up_date=today - timedelta(days=1), method="Call",
                  outcome="Shared birthday package prices.")])

    # --- packages & menus ----------------------------------------------------------------
    gold = Package(name="Wedding Gold", event_type=wedding, price=650000, max_guests=400,
                   description="Stage, entrance, photography, video and sound.")
    gold.items = [PackageItem(service=svc[n]) for n in
                  ["Stage Decoration", "Floral Entrance", "Photography", "Videography", "Sound System"]]
    bday = Package(name="Birthday Fun", event_type=birthday, price=120000, max_guests=100,
                   description="DJ night, photography and sound.")
    bday.items = [PackageItem(service=svc[n]) for n in ["DJ Night", "Photography", "Sound System"]]
    corp = Package(name="Corporate Essentials", event_type=corporate, price=150000, max_guests=300,
                   description="Sound, photography and valet parking.")
    corp.items = [PackageItem(service=svc[n]) for n in ["Sound System", "Photography", "Valet Parking"]]
    add([gold, bday, corp])

    platinum = Menu(name="Wedding Platinum", cuisine="Pakistani", price_per_head=2800, description="Premium wedding menu")
    platinum.items = [MenuItem(name=n, course=c, is_vegetarian=v) for n, c, v in [
        ("Chicken Corn Soup", "Starter", False), ("Mutton Qorma", "Main Course", False),
        ("Chicken Biryani", "Main Course", False), ("Daal Makhni", "Main Course", True),
        ("Gajar Halwa", "Dessert", True), ("Kashmiri Chai", "Beverage", True)]]
    buffet = Menu(name="Corporate Lunch Buffet", cuisine="Continental", price_per_head=2200)
    buffet.items = [MenuItem(name=n, course=c, is_vegetarian=v) for n, c, v in [
        ("Caesar Salad", "Starter", True), ("Grilled Chicken", "Main Course", False),
        ("Pasta Alfredo", "Main Course", True), ("Chocolate Mousse", "Dessert", True)]]
    hitea = Menu(name="Birthday Hi-Tea", cuisine="Mixed", price_per_head=1200)
    hitea.items = [MenuItem(name=n, course=c, is_vegetarian=v) for n, c, v in [
        ("Chicken Sandwiches", "Starter", False), ("Pizza Slices", "Main Course", False),
        ("Birthday Cake", "Dessert", True), ("Soft Drinks", "Beverage", True)]]
    add([platinum, buffet, hitea])

    # --- vendors -------------------------------------------------------------------------
    florists = Vendor(name="Royal Florists", contact_person="Kamran Ali", phone="0300-7654321",
                      email="orders@royalflorists.example.com", city="Lahore")
    florists.services = [VendorService(service=svc["Stage Decoration"], rate=90000),
                         VendorService(service=svc["Floral Entrance"], rate=32000)]
    crockery = Vendor(name="Crockery House", contact_person="Naveed Iqbal", phone="0312-1239876", city="Lahore")
    soundwaves = Vendor(name="Sound Waves", contact_person="Danish Mir", phone="0345-6543210", city="Lahore")
    soundwaves.services = [VendorService(service=svc["Sound System"], rate=25000),
                           VendorService(service=svc["DJ Night"], rate=38000)]
    transport_co = Vendor(name="Rana Transport", contact_person="Rana Tariq", phone="0301-5558889", city="Lahore")
    transport_co.services = [VendorService(service=svc["Guest Transport"], rate=2500)]
    add([florists, crockery, soundwaves, transport_co])

    # --- inventory (opening stock posted as movements) -----------------------------------
    items = {}
    for sku, name, cat, unit, qty, reorder, cost, rentable, rate in [
        ("CHR-001", "Banquet Chair", "Furniture", "pcs", 400, 50, 3500, True, 60),
        ("TBL-001", "Round Table", "Furniture", "pcs", 60, 10, 12000, True, 400),
        ("PLT-001", "Dinner Plate", "Crockery", "pcs", 420, 60, 450, False, 0),
        ("GLS-001", "Water Glass", "Crockery", "pcs", 500, 80, 180, False, 0),
        ("LGT-001", "Fairy Light String", "Lighting", "pcs", 80, 20, 1500, True, 150),
        ("LIN-001", "Table Cloth", "Linen", "pcs", 45, 50, 900, True, 80),
        ("CHF-001", "Chafing Dish", "Catering Equipment", "pcs", 40, 10, 8500, True, 500),
    ]:
        item = InventoryItem(sku=sku, name=name, category=cats[cat], unit=unit, quantity_on_hand=0,
                             reorder_level=reorder, unit_cost=cost, is_rentable=rentable, rental_rate=rate)
        db.session.add(item.record_movement("IN", qty, reference="Opening stock", user=admin))
        items[sku] = item

    # --- staff ---------------------------------------------------------------------------
    staff = [Staff(name=n, designation=d, phone=p, daily_wage=w, joined_on=today - timedelta(days=j), branch=lahore)
             for n, d, p, w, j in [
                 ("Sarah Raza", "Event Manager", "0300-1010101", 6000, 900),
                 ("Bilal Ahmed", "Floor Supervisor", "0300-2020202", 3500, 600),
                 ("Usman Ali", "Driver", "0300-3030303", 2500, 400),
                 ("Ayesha Khan", "Waiter Lead", "0300-4040404", 2500, 300),
                 ("Zain Haider", "Decorator", "0300-5050505", 3000, 200)]]
    staff[0].user = manager
    add(staff)

    # --- bookings ------------------------------------------------------------------------
    def booking(ref, title, customer, etype, venue, days, start, end, guests, status, package=None):
        b = EventBooking(reference=ref, title=title, customer=customer, event_type=etype, venue=venue, package=package,
                         event_date=today + timedelta(days=days), start_time=start, end_time=end,
                         guest_count=guests, status=status, created_by=admin)
        b.venue_hold = VenueHold(venue=venue, reason="Booking", start_at=datetime.combine(b.event_date, start),
                                 end_at=datetime.combine(b.event_date, end))
        return b

    ev1 = booking("EV-0001", "Sara & Ahmed Wedding", sara, wedding, emerald, 5, time(18), time(23), 300, "Confirmed", gold)
    ev2 = booking("EV-0002", "Ali's Birthday Party", ali, birthday, pearl, 8, time(19), time(22), 80, "Confirmed", bday)
    ev3 = booking("EV-0003", "Tech Conference 2026", nexus, conference, garden, 12, time(9), time(17), 450, "Pending")
    ev4 = booking("EV-0004", "Fahad Mehndi Night", fahad, mehndi, crystal, 25, time(20), time(23, 59), 500, "Pending")
    ev5 = booking("EV-0005", "Nexus Annual Dinner", nexus, corporate, emerald, -10, time(19), time(23), 250, "Completed", corp)
    ev6 = booking("EV-0006", "Ayesha's Walima", ayesha, wedding, garden, -30, time(13), time(17), 400, "Completed", gold)
    add([ev1, ev2, ev3, ev4, ev5, ev6])

    ev1.services = [EventService(service=svc[n], quantity=1, unit_price=svc[n].unit_price)
                    for n in ["Stage Decoration", "Photography", "Videography", "Sound System"]]
    ev1.schedules = [EventSchedule(activity=a, start_time=s, end_time=e, responsible=r) for a, s, e, r in [
        ("Venue setup & decoration", time(14), time(17), "Zain Haider"), ("Baraat arrival", time(19), time(19, 30), "Sarah Raza"),
        ("Nikkah ceremony", time(19, 30), time(20, 15), "Sarah Raza"), ("Dinner service", time(21), time(22, 30), "Ayesha Khan")]]
    ev1.assignments = [StaffAssignment(staff=staff[0], duty="Event lead", shift_start=time(14), shift_end=time(23)),
                       StaffAssignment(staff=staff[1], duty="Floor supervision", shift_start=time(16), shift_end=time(23)),
                       StaffAssignment(staff=staff[4], duty="Stage setup", shift_start=time(12), shift_end=time(18))]
    ev2.assignments = [StaffAssignment(staff=staff[3], duty="Service lead", shift_start=time(18), shift_end=time(22))]
    ev1.catering_orders = [CateringOrder(menu=platinum, guest_count=300, price_per_head=2800, status="Confirmed")]
    ev2.catering_orders = [CateringOrder(menu=hitea, guest_count=80, price_per_head=1200)]
    ev5.catering_orders = [CateringOrder(menu=buffet, guest_count=250, price_per_head=2200, status="Served")]
    ev1.decoration_designs = [DecorationDesign(theme="Royal floral stage", color_scheme="Ivory & gold", budget=220000,
                                               vendor=florists, status="Approved")]
    ev2.decoration_designs = [DecorationDesign(theme="Pastel balloon theme", color_scheme="Pink & blue", budget=45000)]

    # --- quotations ----------------------------------------------------------------------
    qt1 = Quotation(reference="QT-0001", customer=hassan, inquiry=inq1, event_type=wedding, package=gold,
                    event_date=inq1.event_date, guest_count=300, valid_until=today + timedelta(days=14),
                    discount=25000, tax_rate=16, status="Sent")
    qt1.items = [QuotationItem(service=i.service, description=i.service.name, quantity=1, unit_price=i.service.unit_price)
                 for i in gold.items] + [QuotationItem(description="Wedding Platinum menu (300 guests)", quantity=300,
                                                       unit_price=2800)]
    qt2 = Quotation(reference="QT-0002", customer=nexus, event_type=corporate, package=corp, guest_count=250,
                    event_date=ev5.event_date, valid_until=today - timedelta(days=20), status="Converted")
    qt2.items = [QuotationItem(description="Corporate Essentials package", quantity=1, unit_price=150000)]
    ev5.quotation = qt2
    add([qt1, qt2])

    # --- invoices & payments -------------------------------------------------------------
    def invoice(number, customer, bkg, issued_days_ago, lines, payments, tax=0, discount=0):
        inv = Invoice(number=number, customer=customer, booking=bkg, issue_date=today - timedelta(days=issued_days_ago),
                      due_date=today - timedelta(days=issued_days_ago) + timedelta(days=10), tax_rate=tax, discount=discount)
        inv.items = [InvoiceItem(description=d, quantity=q, unit_price=p) for d, q, p in lines]
        inv.payments = [Payment(amount=a, method=m, paid_on=today - timedelta(days=d), received_by=accountant)
                        for a, m, d in payments]
        inv.refresh_status()
        return inv

    add([
        invoice("INV-0001", sara, ev1, 12, [("Venue hire — Emerald Hall", 1, 180000), ("Wedding Gold package", 1, 650000),
                                            ("Catering — Wedding Platinum", 300, 2800)],
                [(300000, "Bank Transfer", 12), (250000, "Cash", 3)]),
        invoice("INV-0002", ali, ev2, 6, [("Venue hire — Pearl Banquet", 1, 145000), ("Birthday Fun package", 1, 120000),
                                          ("Catering — Birthday Hi-Tea", 80, 1200)], [(100000, "Cash", 1)]),
        invoice("INV-0003", nexus, ev5, 15, [("Venue hire — Emerald Hall", 1, 180000), ("Corporate Essentials", 1, 150000),
                                             ("Catering — Corporate Buffet", 250, 2200)],
                [(500000, "Bank Transfer", 14), (380000, "Card", 9)]),
        invoice("INV-0004", ayesha, ev6, 40, [("Venue hire — Garden Marquee", 1, 260000), ("Wedding Gold package", 1, 650000)],
                [(910000, "Bank Transfer", 32)]),
        invoice("INV-0005", fahad, ev4, 2, [("Venue hire — Crystal Lawn (advance)", 1, 320000)], [], tax=16),
    ])

    # --- expenses, purchasing, rentals, tasks, transport ---------------------------------
    add([Expense(category=c, description=d, amount=a, expense_date=today - timedelta(days=days), status=s, vendor=v,
                 booking=b, branch=lahore, created_by=accountant) for c, d, a, days, s, v, b in [
        ("Decoration", "Floral decoration for Nexus dinner", 70000, 10, "Paid", florists, ev5),
        ("Transport", "Fuel & logistics", 18500, 3, "Paid", None, None),
        ("Catering", "Kitchen supplies", 42000, 1, "Approved", None, None),
        ("Other", "Generator rent", 12000, 0, "Pending", None, ev3),
        ("Salaries", "Event staff wages — Nexus dinner", 28000, 9, "Paid", None, ev5),
        ("Utilities", "Electricity bill — Emerald Hall", 65000, 20, "Paid", None, None),
    ]])
    pr1 = PurchaseRequest(reference="PR-0001", item=items["LIN-001"], requested_by=manager, quantity=50,
                          reason="Table cloths below reorder level", status="Ordered")
    pr2 = PurchaseRequest(reference="PR-0002", item=items["PLT-001"], requested_by=manager, quantity=100,
                          reason="Extra plates for wedding season", status="Pending")
    po1 = PurchaseOrder(reference="PO-0001", vendor=crockery, purchase_request=pr1, order_date=today - timedelta(days=2),
                        expected_date=today + timedelta(days=5), status="Ordered")
    po1.items = [PurchaseOrderItem(item=items["LIN-001"], quantity=50, unit_cost=900)]
    add([pr1, pr2, po1])
    ro1 = RentalOrder(reference="RO-0001", customer=umar, start_date=today + timedelta(days=3),
                      end_date=today + timedelta(days=4), deposit=25000, status="Reserved")
    ro1.items = [RentalOrderItem(item=items["CHR-001"], quantity=120, daily_rate=60),
                 RentalOrderItem(item=items["TBL-001"], quantity=12, daily_rate=400)]
    add([ro1])
    add([Task(title=t, booking=b, assignee=a, due_date=today + timedelta(days=d), priority=p, status=s)
         for t, b, a, d, p, s in [
             ("Setup at Emerald Hall", ev1, staff[0], 5, "High", "In Progress"),
             ("Approve final guest count", ev1, staff[0], 1, "High", "To Do"),
             ("Confirm sound check", ev3, staff[1], 11, "Medium", "To Do"),
             ("Collect rental returns", None, staff[2], 4, "Medium", "To Do"),
             ("Print seating plan", ev1, staff[3], 3, "Low", "Done"),
             ("Book photographer", ev4, staff[0], 15, "Medium", "To Do")]])
    add([TransportTrip(booking=ev1, driver=staff[2], vehicle="Shehzore · LEA-4521", origin="Main store",
                       destination="Emerald Hall", trip_date=ev1.event_date, status="Planned"),
         TransportTrip(booking=ev5, driver=staff[2], vehicle="Suzuki Ravi · LHR-778", origin="Emerald Hall",
                       destination="Main store", trip_date=ev5.event_date, status="Returned")])
    db.session.commit()


@click.command("schema-report")
@click.option("--output", default="SCHEMA_REPORT.md", show_default=True)
def schema_report(output):
    """Inspect the real database (not the Python classes) and document every table."""
    inspector = inspect(db.engine)
    tables = sorted(t for t in inspector.get_table_names() if t != "alembic_version")
    relationships = sorted((mapper.class_.__name__, rel.key, rel.direction.name, rel.mapper.class_.__name__,
                            "yes" if rel.secondary is not None else "")
                           for mapper in db.Model.registry.mappers for rel in mapper.relationships)
    lines = ["# Database Schema Report", "",
             f"Generated by `flask schema-report` on {datetime.now():%d %b %Y %H:%M} from `{os.path.basename(db.engine.url.database or "memory")}`.",
             "", f"**Total tables: {len(tables)}** · **Foreign keys: "
             f"{sum(len(inspector.get_foreign_keys(t)) for t in tables)}** · **ORM relationships: {len(relationships)}**", "",
             "## Tables", "", "| # | Table | Columns | Primary key | Foreign keys |", "|---:|---|---:|---|---|"]
    for n, table in enumerate(tables, 1):
        fks = ", ".join(f"{','.join(fk['constrained_columns'])} → {fk['referred_table']}"
                        for fk in inspector.get_foreign_keys(table)) or "—"
        pk = ", ".join(inspector.get_pk_constraint(table)["constrained_columns"])
        lines.append(f"| {n} | `{table}` | {len(inspector.get_columns(table))} | {pk} | {fks} |")
    lines += ["", "## Columns", ""]
    for table in tables:
        uniques = {c for u in inspector.get_unique_constraints(table) for c in u["column_names"] if len(u["column_names"]) == 1}
        uniques |= {c for i in inspector.get_indexes(table) if i["unique"] for c in i["column_names"]}
        lines += [f"### `{table}`", "", "| Column | Type | Nullable | Notes |", "|---|---|---|---|"]
        pk = set(inspector.get_pk_constraint(table)["constrained_columns"])
        fk_cols = {c: fk["referred_table"] for fk in inspector.get_foreign_keys(table) for c in fk["constrained_columns"]}
        for col in inspector.get_columns(table):
            notes = [n for n, cond in [("PK", col["name"] in pk), (f"FK → {fk_cols.get(col['name'])}", col["name"] in fk_cols),
                                       ("unique", col["name"] in uniques)] if cond]
            lines.append(f"| {col['name']} | {col['type']} | {'yes' if col['nullable'] else 'no'} | {', '.join(notes)} |")
        lines.append("")
    lines += ["## ORM relationships", "", "| Model | Attribute | Direction | Target | Many-to-many via association table |",
              "|---|---|---|---|---|"]
    lines += [f"| {m} | `{k}` | {d} | {t} | {s} |" for m, k, d, t, s in relationships]
    with open(output, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    click.echo(f"{len(tables)} tables written to {os.path.abspath(output)}")
