"""Master data (branches, event types, inventory categories) and access control."""
from wtforms import BooleanField, SelectMultipleField, StringField
from wtforms.validators import DataRequired, Length, Optional, ValidationError
from wtforms.widgets import CheckboxInput, ListWidget

from app.forms.common import PHONE, BaseForm, Unique, choices, strip
from app.models import Branch, EventType, InventoryCategory, Permission, Role


class MultiCheckboxField(SelectMultipleField):
    widget = ListWidget(prefix_label=False)
    option_widget = CheckboxInput()


class BranchForm(BaseForm):
    name = StringField("Branch name", filters=[strip], validators=[
        DataRequired(), Length(max=100), Unique(Branch, "name", "A branch with this name already exists.")])
    city = StringField("City", filters=[strip], validators=[DataRequired(), Length(max=60)])
    address = StringField("Address", filters=[strip], validators=[Optional(), Length(max=255)])
    phone = StringField("Phone", filters=[strip], validators=[Optional(), PHONE])
    is_active = BooleanField("Active", default=True)


class EventTypeForm(BaseForm):
    name = StringField("Event type", filters=[strip], validators=[
        DataRequired(), Length(max=60), Unique(EventType, "name", "This event type already exists.")])
    description = StringField("Description", filters=[strip], validators=[Optional(), Length(max=255)])


class CategoryForm(BaseForm):
    name = StringField("Category", filters=[strip], validators=[
        DataRequired(), Length(max=60), Unique(InventoryCategory, "name", "This category already exists.")])
    description = StringField("Description", filters=[strip], validators=[Optional(), Length(max=255)])


class RoleForm(BaseForm):
    name = StringField("Role name", filters=[strip], validators=[
        DataRequired(), Length(max=50), Unique(Role, "name", "This role already exists.")])
    description = StringField("Description", filters=[strip], validators=[Optional(), Length(max=255)])
    permission_ids = MultiCheckboxField("Permissions", coerce=int)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.permission_ids.choices = choices(Permission, lambda p: f"{p.code} — {p.description}",
                                              order_by=Permission.code, blank=None)


class UserAccessForm(BaseForm):
    active = BooleanField("Account active")
    role_ids = MultiCheckboxField("Roles", coerce=int)

    def __init__(self, *args, current_user_id=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.current_user_id = current_user_id
        self.role_ids.choices = choices(Role, order_by=Role.name, blank=None)

    def validate_active(self, field):
        if self.instance and self.instance.id == self.current_user_id and not field.data:
            raise ValidationError("You cannot deactivate your own account.")
