"""Shared helpers used by every model module."""
from datetime import datetime

from sqlalchemy import func

from app.extensions import db


def local_now():
    """Current local time — the app runs at a single site, so local time is what users expect."""
    return datetime.now()


class TimestampMixin:
    """Adds ``created_at`` / ``updated_at`` audit columns to a model."""
    created_at = db.Column(db.DateTime, nullable=False, default=local_now)
    updated_at = db.Column(db.DateTime, nullable=False, default=local_now, onupdate=local_now)


def next_reference(model, prefix, width=4):
    """Return the next human-readable reference such as ``EV-0007``.

    Uses MAX(id)+1, which is sufficient for a single SQLite database.
    """
    last_id = db.session.query(func.max(model.id)).scalar() or 0
    return f"{prefix}{str(last_id + 1).zfill(width)}"


def money(value):
    """Round a money value to 2 decimals (None-safe)."""
    return round(float(value or 0), 2)
