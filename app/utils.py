"""Small helpers shared by all blueprints, so view functions stay short."""
from functools import wraps

from flask import abort, current_app, flash, redirect, render_template, request
from flask_login import current_user
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import ActivityLog

PER_PAGE_COOKIE = "per_page"
PER_PAGE_OPTIONS = (5, 10, 25, 50)
SKIP_FIELDS = {"csrf_token", "submit"}


# ---------------------------------------------------------------- forms -> models
def fill_model(obj, form):
    """Copy submitted form data onto a model instance.

    Only fields that exist on the model are copied. Optional foreign-key
    select boxes use 0 for "none", which is stored as NULL.
    """
    for name, field in form._fields.items():
        if name in SKIP_FIELDS or not hasattr(type(obj), name):
            continue
        value = field.data
        if name.endswith("_id") and value == 0:
            value = None
        if isinstance(value, str):
            value = value.strip()
            if value == "" and not field.flags.required:
                value = None                # store empty optional text as NULL
        setattr(obj, name, value)
    return obj


def flash_form_errors(form):
    """Used when a nested form posts to its own route and we redirect back (PRG)."""
    for field_name, errors in form.errors.items():
        label = getattr(form, field_name).label.text if hasattr(form, field_name) else field_name
        for error in errors:
            flash(f"{label}: {error}", "danger")


# ---------------------------------------------------------------- persistence
def log_activity(action, entity, description, entity_id=None):
    """Write one row to the activity log (committed together with the main change)."""
    db.session.add(ActivityLog(
        user_id=current_user.id if current_user and current_user.is_authenticated else None,
        action=action,
        entity_type=entity if isinstance(entity, str) else type(entity).__name__,
        entity_id=entity_id if entity_id is not None else getattr(entity, "id", None),
        description=description[:255],
    ))


def save(obj, action, description):
    """Add + commit an object and record the change in the activity log."""
    db.session.add(obj)
    db.session.flush()                      # assigns obj.id before logging
    log_activity(action, obj, description)
    db.session.commit()


def safe_delete(obj, description):
    """Delete a record; if other records still depend on it, roll back and explain."""
    entity, entity_id = type(obj).__name__, obj.id
    try:
        db.session.delete(obj)
        log_activity("deleted", entity, description, entity_id)
        db.session.commit()
        flash(f"{description} deleted.", "success")
        return True
    except IntegrityError:
        db.session.rollback()
        flash(f"Cannot delete {description}: other records still depend on it.", "danger")
        return False


def edit_record(obj, form, label, back_url, check=None):
    """Shared UPDATE view for child records (items, payments, contacts …).

    GET  -> show the shared form pre-filled with ``obj``.
    POST -> validate on the server, copy the data, run an optional business
            ``check`` (returns an error message or None), commit, flash, redirect (PRG).
    """
    if form.validate_on_submit():
        fill_model(obj, form)
        error = check() if check else None
        if error:
            db.session.rollback()
            flash(error, "danger")
            return redirect(back_url)
        try:
            save(obj, "updated", f"{label} updated")
        except IntegrityError:
            db.session.rollback()
            flash(f"Could not update {label}: it would duplicate an existing entry.", "danger")
            return redirect(back_url)
        flash(f"{label} updated.", "success")
        return redirect(back_url)
    return render_template("shared/form.html", form=form, title=f"Edit {label}", cancel_url=back_url)


# ---------------------------------------------------------------- listing helpers
def get_per_page():
    """Rows per page come from a cookie the user sets on any list page."""
    try:
        value = int(request.cookies.get(PER_PAGE_COOKIE, current_app.config["ITEMS_PER_PAGE"]))
    except ValueError:
        value = current_app.config["ITEMS_PER_PAGE"]
    return value if value in PER_PAGE_OPTIONS else current_app.config["ITEMS_PER_PAGE"]


def paginate(select_stmt):
    page = request.args.get("page", 1, type=int)
    return db.paginate(select_stmt, page=page, per_page=get_per_page(), error_out=False)


# ---------------------------------------------------------------- authorisation
def permission_required(code):
    """Decorator: allow the view only if one of the user's roles grants ``code``."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not current_user.is_authenticated or not current_user.has_permission(code):
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator
