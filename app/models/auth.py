"""Users, roles, permissions (many-to-many) and the activity log."""
from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db
from app.models.base import TimestampMixin, local_now


class UserRole(db.Model):
    """Association table: a user can hold many roles (M:N User <-> Role)."""
    __tablename__ = "user_roles"
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    role_id = db.Column(db.Integer, db.ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True)
    assigned_at = db.Column(db.DateTime, nullable=False, default=local_now)


class RolePermission(db.Model):
    """Association table: a role grants many permissions (M:N Role <-> Permission)."""
    __tablename__ = "role_permissions"
    role_id = db.Column(db.Integer, db.ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True)
    permission_id = db.Column(db.Integer, db.ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True)


class Role(db.Model):
    __tablename__ = "roles"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), unique=True, nullable=False)
    description = db.Column(db.String(255))

    permissions = db.relationship("Permission", secondary="role_permissions", back_populates="roles",
                                  order_by="Permission.code")
    users = db.relationship("User", secondary="user_roles", back_populates="roles")

    def __repr__(self):
        return f"<Role {self.name}>"


class Permission(db.Model):
    __tablename__ = "permissions"
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(60), unique=True, nullable=False)
    description = db.Column(db.String(255))

    roles = db.relationship("Role", secondary="role_permissions", back_populates="permissions")


class User(UserMixin, TimestampMixin, db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    active = db.Column(db.Boolean, nullable=False, default=True)
    branch_id = db.Column(db.Integer, db.ForeignKey("branches.id"))
    last_login_at = db.Column(db.DateTime)

    branch = db.relationship("Branch", back_populates="users")
    roles = db.relationship("Role", secondary="user_roles", back_populates="users")
    activity_logs = db.relationship("ActivityLog", back_populates="user")
    staff_profile = db.relationship("Staff", back_populates="user", uselist=False)

    # Werkzeug hashing: the plain password is never stored.
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @property
    def is_active(self):  # used by Flask-Login to block disabled accounts
        return self.active

    def has_role(self, name):
        return any(role.name == name for role in self.roles)

    def has_permission(self, code):
        return any(p.code == code for role in self.roles for p in role.permissions)

    @property
    def role_names(self):
        return ", ".join(role.name for role in self.roles) or "No role"

    @property
    def initials(self):
        return "".join(part[0] for part in self.name.split()[:2]).upper()


class ActivityLog(db.Model):
    """Audit trail: who did what to which record, and when."""
    __tablename__ = "activity_logs"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    action = db.Column(db.String(20), nullable=False)        # created / updated / deleted / login ...
    entity_type = db.Column(db.String(60), nullable=False)
    entity_id = db.Column(db.Integer)
    description = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=local_now, index=True)

    user = db.relationship("User", back_populates="activity_logs")
