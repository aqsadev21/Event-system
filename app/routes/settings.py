"""Admin area: master data, roles & permissions, user access and the activity log.

Every route requires the ``manage_settings`` permission (see utils.permission_required).
"""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.forms.settings import BranchForm, CategoryForm, EventTypeForm, RoleForm, UserAccessForm
from app.models import ActivityLog, Branch, EventType, InventoryCategory, Permission, Role, User
from app.utils import fill_model, paginate, permission_required, safe_delete, save

bp = Blueprint("settings", __name__, url_prefix="/settings")

# Simple lookup tables share one set of CRUD routes: /settings/<kind>/...
MASTER_DATA = {
    "branches": {"model": Branch, "form": BranchForm, "title": "Branches", "order": Branch.name,
                 "columns": [("name", "Name"), ("city", "City"), ("phone", "Phone"), ("is_active", "Active")]},
    "event-types": {"model": EventType, "form": EventTypeForm, "title": "Event Types", "order": EventType.name,
                    "columns": [("name", "Name"), ("description", "Description")]},
    "inventory-categories": {"model": InventoryCategory, "form": CategoryForm, "title": "Inventory Categories",
                             "order": InventoryCategory.name,
                             "columns": [("name", "Name"), ("description", "Description")]},
}


@bp.before_request
@login_required
@permission_required("manage_settings")
def require_admin():
    pass


def get_master(kind):
    if kind not in MASTER_DATA:
        abort(404)
    return MASTER_DATA[kind]


@bp.route("/")
def index():
    counts = {kind: db.session.scalar(db.select(db.func.count()).select_from(cfg["model"]))
              for kind, cfg in MASTER_DATA.items()}
    return render_template("settings/index.html", master=MASTER_DATA, counts=counts,
                           roles=db.session.scalars(db.select(Role).order_by(Role.name)).all(),
                           user_count=db.session.scalar(db.select(db.func.count(User.id))))


# ================================================================ master data (generic)
@bp.route("/<string:kind>/")
def master_index(kind):
    cfg = get_master(kind)
    pagination = paginate(db.select(cfg["model"]).order_by(cfg["order"]))
    return render_template("settings/master_index.html", cfg=cfg, kind=kind, pagination=pagination)


@bp.route("/<string:kind>/create", methods=["GET", "POST"])
def master_create(kind):
    cfg = get_master(kind)
    form = cfg["form"]()
    if form.validate_on_submit():
        record = fill_model(cfg["model"](), form)
        save(record, "created", f"{cfg['title']}: {record.name} created")
        flash(f"{record.name} added.", "success")
        return redirect(url_for("settings.master_index", kind=kind))
    return render_template("shared/form.html", form=form, title=f"Add to {cfg['title']}",
                           cancel_url=url_for("settings.master_index", kind=kind))


@bp.route("/<string:kind>/<int:id>/edit", methods=["GET", "POST"])
def master_edit(kind, id):
    cfg = get_master(kind)
    record = db.get_or_404(cfg["model"], id)
    form = cfg["form"](obj=record)
    if form.validate_on_submit():
        fill_model(record, form)
        save(record, "updated", f"{cfg['title']}: {record.name} updated")
        flash(f"{record.name} updated.", "success")
        return redirect(url_for("settings.master_index", kind=kind))
    return render_template("shared/form.html", form=form, title=f"Edit {record.name}",
                           cancel_url=url_for("settings.master_index", kind=kind))


@bp.route("/<string:kind>/<int:id>/delete", methods=["POST"])
def master_delete(kind, id):
    cfg = get_master(kind)
    record = db.get_or_404(cfg["model"], id)
    safe_delete(record, record.name)
    return redirect(url_for("settings.master_index", kind=kind))


# ================================================================ roles & permissions
@bp.route("/roles/create", methods=["GET", "POST"])
def role_create():
    form = RoleForm()
    if form.validate_on_submit():
        role = fill_model(Role(), form)
        role.permissions = db.session.scalars(db.select(Permission).where(Permission.id.in_(form.permission_ids.data))).all()
        save(role, "created", f"Role {role.name} created")
        flash("Role created.", "success")
        return redirect(url_for("settings.index"))
    return render_template("shared/form.html", form=form, title="Add Role", cancel_url=url_for("settings.index"))


@bp.route("/roles/<int:id>/edit", methods=["GET", "POST"])
def role_edit(id):
    role = db.get_or_404(Role, id)
    form = RoleForm(obj=role)
    if request.method == "GET":
        form.permission_ids.data = [p.id for p in role.permissions]
    if form.validate_on_submit():
        fill_model(role, form)
        role.permissions = db.session.scalars(db.select(Permission).where(Permission.id.in_(form.permission_ids.data))).all()
        if role in current_user.roles and not current_user.has_permission("manage_settings"):
            db.session.rollback()
            flash("You cannot remove your own access to settings.", "danger")
            return redirect(url_for("settings.role_edit", id=id))
        save(role, "updated", f"Role {role.name} updated")
        flash("Role updated.", "success")
        return redirect(url_for("settings.index"))
    return render_template("shared/form.html", form=form, title=f"Edit role: {role.name}",
                           cancel_url=url_for("settings.index"))


@bp.route("/roles/<int:id>/delete", methods=["POST"])
def role_delete(id):
    role = db.get_or_404(Role, id)
    if role.users:
        flash("This role is assigned to users. Remove it from them first.", "danger")
    else:
        safe_delete(role, f"Role {role.name}")
    return redirect(url_for("settings.index"))


# ================================================================ users
@bp.route("/users")
def users():
    pagination = paginate(db.select(User).order_by(User.name))
    return render_template("settings/users.html", pagination=pagination)


@bp.route("/users/<int:id>/edit", methods=["GET", "POST"])
def user_edit(id):
    user = db.get_or_404(User, id)
    form = UserAccessForm(obj=user, current_user_id=current_user.id)
    if request.method == "GET":
        form.role_ids.data = [r.id for r in user.roles]
    if form.validate_on_submit():
        user.active = form.active.data
        user.roles = db.session.scalars(db.select(Role).where(Role.id.in_(form.role_ids.data))).all()
        if user.id == current_user.id and not user.has_permission("manage_settings"):
            db.session.rollback()
            flash("You cannot remove your own administrator access.", "danger")
            return redirect(url_for("settings.user_edit", id=id))
        save(user, "updated", f"Access for {user.email} updated")
        flash("User access updated.", "success")
        return redirect(url_for("settings.users"))
    return render_template("shared/form.html", form=form, title=f"Access for {user.name}",
                           cancel_url=url_for("settings.users"))


@bp.route("/activity")
def activity():
    entity = request.args.get("entity", "")
    stmt = db.select(ActivityLog).order_by(ActivityLog.created_at.desc())
    if entity:
        stmt = stmt.where(ActivityLog.entity_type == entity)
    entities = db.session.scalars(db.select(ActivityLog.entity_type).distinct().order_by(ActivityLog.entity_type)).all()
    return render_template("settings/activity.html", pagination=paginate(stmt), entity=entity, entities=entities)


@bp.route("/users/<int:id>/delete", methods=["POST"])
def user_delete(id):
    user = db.get_or_404(User, id)
    if user.id == current_user.id:
        flash("You cannot delete your own account.", "danger")
    else:
        safe_delete(user, f"User {user.email}")       # blocked if the user created bookings, payments ...
    return redirect(url_for("settings.users"))
