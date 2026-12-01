"""Staff CRUD, tasks CRUD and transport trips CRUD."""
from datetime import date

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import login_required

from app.extensions import db
from app.forms.staff import StaffForm, TaskForm, TripForm
from app.models import Staff, Task, TransportTrip
from app.utils import fill_model, paginate, safe_delete, save

staff_bp = Blueprint("staff", __name__, url_prefix="/staff")
tasks_bp = Blueprint("tasks", __name__, url_prefix="/tasks")
transport_bp = Blueprint("transport", __name__, url_prefix="/transport")


@staff_bp.before_request
@tasks_bp.before_request
@transport_bp.before_request
@login_required
def require_login():
    pass


# ================================================================ staff
@staff_bp.route("/")
def index():
    q = request.args.get("q", "").strip()
    status = request.args.get("status", "")
    stmt = db.select(Staff).order_by(Staff.name)
    if q:
        stmt = stmt.where(db.or_(Staff.name.ilike(f"%{q}%"), Staff.designation.ilike(f"%{q}%")))
    if status:
        stmt = stmt.where(Staff.status == status)
    return render_template("staff/index.html", pagination=paginate(stmt), q=q, status=status,
                           statuses=Staff.STATUSES)


@staff_bp.route("/create", methods=["GET", "POST"])
def create():
    form = StaffForm()
    if form.validate_on_submit():
        member = fill_model(Staff(), form)
        save(member, "created", f"Staff member {member.name} added")
        flash("Staff member added.", "success")
        return redirect(url_for("staff.detail", id=member.id))
    return render_template("shared/form.html", form=form, title="Add Staff Member", cancel_url=url_for("staff.index"))


@staff_bp.route("/<int:id>")
def detail(id):
    member = db.get_or_404(Staff, id)
    upcoming = sorted((a for a in member.assignments if a.booking.event_date >= date.today()),
                      key=lambda a: a.booking.event_date)
    return render_template("staff/detail.html", member=member, upcoming=upcoming)


@staff_bp.route("/<int:id>/edit", methods=["GET", "POST"])
def edit(id):
    member = db.get_or_404(Staff, id)
    form = StaffForm(obj=member)
    if form.validate_on_submit():
        fill_model(member, form)
        save(member, "updated", f"Staff member {member.name} updated")
        flash("Staff member updated.", "success")
        return redirect(url_for("staff.detail", id=id))
    return render_template("shared/form.html", form=form, title=f"Edit {member.name}",
                           cancel_url=url_for("staff.detail", id=id))


@staff_bp.route("/<int:id>/delete", methods=["POST"])
def delete(id):
    member = db.get_or_404(Staff, id)
    safe_delete(member, f"Staff member {member.name}")
    return redirect(url_for("staff.index"))


# ================================================================ tasks
@tasks_bp.route("/", endpoint="index")
def task_index():
    status = request.args.get("status", "")
    priority = request.args.get("priority", "")
    stmt = db.select(Task).order_by(Task.status == "Done", Task.due_date)
    if status:
        stmt = stmt.where(Task.status == status)
    if priority:
        stmt = stmt.where(Task.priority == priority)
    return render_template("tasks/index.html", pagination=paginate(stmt), status=status, priority=priority,
                           statuses=Task.STATUSES, priorities=Task.PRIORITIES)


@tasks_bp.route("/create", methods=["GET", "POST"], endpoint="create")
def task_create():
    form = TaskForm(booking_id=request.args.get("booking_id", 0, type=int))
    if form.validate_on_submit():
        task = fill_model(Task(), form)
        save(task, "created", f"Task '{task.title}' created")
        flash("Task created.", "success")
        return redirect(url_for("tasks.detail", id=task.id))
    return render_template("shared/form.html", form=form, title="New Task", cancel_url=url_for("tasks.index"))


@tasks_bp.route("/<int:id>", endpoint="detail")
def task_detail(id):
    return render_template("tasks/detail.html", task=db.get_or_404(Task, id))


@tasks_bp.route("/<int:id>/edit", methods=["GET", "POST"], endpoint="edit")
def task_edit(id):
    task = db.get_or_404(Task, id)
    form = TaskForm(obj=task)
    if form.validate_on_submit():
        fill_model(task, form)
        save(task, "updated", f"Task '{task.title}' updated")
        flash("Task updated.", "success")
        return redirect(url_for("tasks.detail", id=id))
    return render_template("shared/form.html", form=form, title="Edit Task", cancel_url=url_for("tasks.detail", id=id))


@tasks_bp.route("/<int:id>/complete", methods=["POST"], endpoint="complete")
def task_complete(id):
    task = db.get_or_404(Task, id)
    task.status = "To Do" if task.status == "Done" else "Done"
    save(task, "updated", f"Task '{task.title}' marked {task.status}")
    flash(f"Task marked {task.status}.", "success")
    return redirect(request.referrer if request.referrer and request.referrer.startswith(request.host_url)
                    else url_for("tasks.index"))


@tasks_bp.route("/<int:id>/delete", methods=["POST"], endpoint="delete")
def task_delete(id):
    task = db.get_or_404(Task, id)
    safe_delete(task, f"Task '{task.title}'")
    return redirect(url_for("tasks.index"))


# ================================================================ transport
@transport_bp.route("/", endpoint="index")
def trip_index():
    stmt = db.select(TransportTrip).order_by(TransportTrip.trip_date.desc())
    return render_template("transport/index.html", pagination=paginate(stmt))


@transport_bp.route("/create", methods=["GET", "POST"], endpoint="create")
def trip_create():
    form = TripForm(booking_id=request.args.get("booking_id", 0, type=int))
    if form.validate_on_submit():
        trip = fill_model(TransportTrip(), form)
        save(trip, "created", f"Trip {trip.origin} → {trip.destination} planned")
        flash("Trip planned.", "success")
        return redirect(url_for("transport.index"))
    return render_template("shared/form.html", form=form, title="Plan Dispatch", cancel_url=url_for("transport.index"))


@transport_bp.route("/<int:id>/edit", methods=["GET", "POST"], endpoint="edit")
def trip_edit(id):
    trip = db.get_or_404(TransportTrip, id)
    form = TripForm(obj=trip)
    if form.validate_on_submit():
        fill_model(trip, form)
        save(trip, "updated", f"Trip #{trip.id} updated")
        flash("Trip updated.", "success")
        return redirect(url_for("transport.index"))
    return render_template("shared/form.html", form=form, title=f"Edit Trip #{id}", cancel_url=url_for("transport.index"))


@transport_bp.route("/<int:id>/delete", methods=["POST"], endpoint="delete")
def trip_delete(id):
    trip = db.get_or_404(TransportTrip, id)
    safe_delete(trip, f"Trip #{trip.id}")
    return redirect(url_for("transport.index"))
