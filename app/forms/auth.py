from flask_wtf import FlaskForm
from wtforms import BooleanField, EmailField, PasswordField, StringField, SubmitField
from wtforms.validators import DataRequired, Email, EqualTo, Length, Regexp

from app.forms.common import Unique, lower_strip, strip
from app.models import User

STRONG_PASSWORD = Regexp(r"^(?=.*[A-Za-z])(?=.*\d).{8,}$",
                         message="Use at least 8 characters with letters and numbers.")


class LoginForm(FlaskForm):
    email = EmailField("Email address", filters=[lower_strip],
                       validators=[DataRequired(), Email(message="Enter a valid email address.")])
    password = PasswordField("Password", validators=[DataRequired()])
    remember = BooleanField("Remember me")
    submit = SubmitField("Log in")


class RegisterForm(FlaskForm):
    instance = None  # used by the Unique validator
    name = StringField("Full name", filters=[strip], validators=[DataRequired(), Length(min=3, max=120)])
    email = EmailField("Email address", filters=[lower_strip], validators=[
        DataRequired(), Email(message="Enter a valid email address."),
        Unique(User, "email", "An account with this email already exists."),
    ])
    password = PasswordField("Password", validators=[DataRequired(), STRONG_PASSWORD])
    confirm_password = PasswordField("Confirm password", validators=[
        DataRequired(), EqualTo("password", message="Passwords must match.")])
    submit = SubmitField("Create account")
