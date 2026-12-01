"""Expenses CRUD."""
from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func

from app.extensions import db
from app.forms.finance import ExpenseForm
from app.models import Expense
from app.utils import fill_model, paginate, safe_delete, save

bp = Blueprint("expenses", __name__, url_prefix="/expenses")


@bp.before_request
@login_required
def require_login():
    pass


@bp.route("/")
def index():
    category = request.args.get("category", "")
    status = request.args.get("status", "")
    stmt = db.select(Expense).order_by(Expense.expense_date.desc())
    total_stmt = db.select(func.coalesce(func.sum(Expense.amount), 0))
    if category:
        stmt, total_stmt = stmt.where(Expense.category == category), total_stmt.where(Expense.category == category)
    if status:
        stmt, total_stmt = stmt.where(Expense.status == status), total_stmt.where(Expense.status == status)
    return render_template("expenses/index.html", pagination=paginate(stmt), total=db.session.scalar(total_stmt),
                           category=category, status=status, categories=Expense.CATEGORIES, statuses=Expense.STATUSES)


@bp.route("/create", methods=["GET", "POST"])
def create():
    form = ExpenseForm(booking_id=request.args.get("booking_id", 0, type=int))
    if form.validate_on_submit():
        expense = fill_model(Expense(created_by_id=current_user.id), form)
        save(expense, "created", f"Expense '{expense.description}' recorded")
        flash("Expense recorded.", "success")
        return redirect(url_for("expenses.detail", id=expense.id))
    return render_template("shared/form.html", form=form, title="Add Expense", cancel_url=url_for("expenses.index"))


@bp.route("/<int:id>")
def detail(id):
    return render_template("expenses/detail.html", expense=db.get_or_404(Expense, id))


@bp.route("/<int:id>/edit", methods=["GET", "POST"])
def edit(id):
    expense = db.get_or_404(Expense, id)
    form = ExpenseForm(obj=expense)
    if form.validate_on_submit():
        fill_model(expense, form)
        save(expense, "updated", f"Expense #{expense.id} updated")
        flash("Expense updated.", "success")
        return redirect(url_for("expenses.detail", id=id))
    return render_template("shared/form.html", form=form, title=f"Edit Expense #{id}",
                           cancel_url=url_for("expenses.detail", id=id))


@bp.route("/<int:id>/delete", methods=["POST"])
def delete(id):
    expense = db.get_or_404(Expense, id)
    safe_delete(expense, f"Expense #{expense.id}")
    return redirect(url_for("expenses.index"))
