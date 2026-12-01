"""Building blocks reused by every form module.

All validation here runs on the SERVER (inside ``form.validate_on_submit()``),
so it still applies if a user disables or bypasses browser validation.
"""
from flask_wtf import FlaskForm
from wtforms import SubmitField
from wtforms.validators import Regexp, ValidationError

from app.extensions import db

PHONE = Regexp(r"^\+?[0-9][0-9\-\s]{6,18}$", message="Enter a valid phone number (digits, spaces or dashes).")


def lower_strip(value):
    return value.strip().lower() if isinstance(value, str) else value


def strip(value):
    return value.strip() if isinstance(value, str) else value


class BaseForm(FlaskForm):
    """Remembers the record being edited (``obj=``) so validators can exclude it."""
    submit = SubmitField("Save")

    def __init__(self, *args, **kwargs):
        self.instance = kwargs.get("obj")
        super().__init__(*args, **kwargs)


class Unique:
    """Server-side uniqueness check, e.g. no two customers with the same email."""

    def __init__(self, model, column, message=None):
        self.model, self.column = model, column
        self.message = message or "This value is already in use."

    def __call__(self, form, field):
        if field.data in (None, ""):
            return
        query = db.select(self.model).where(getattr(self.model, self.column) == field.data)
        existing = db.session.scalar(query)
        instance = getattr(form, "instance", None)
        if existing and (instance is None or existing.id != instance.id):
            raise ValidationError(self.message)


class ExistsIn:
    """Relationship validation: a submitted foreign key must point to a real row."""

    def __init__(self, model, optional=False):
        self.model, self.optional = model, optional

    def __call__(self, form, field):
        if self.optional and not field.data:
            return
        if not field.data or db.session.get(self.model, field.data) is None:
            raise ValidationError("Please choose a valid option.")


def choices(model, label=str, order_by=None, blank="— Select —", where=None):
    """Build ``[(id, label)]`` for a SelectField from database rows."""
    stmt = db.select(model)
    if where is not None:
        stmt = stmt.where(where)
    stmt = stmt.order_by(order_by if order_by is not None else model.id)
    rows = [(row.id, label(row)) for row in db.session.scalars(stmt)]
    return ([(0, blank)] if blank else []) + rows


def static_choices(values):
    return [(v, v) for v in values]
