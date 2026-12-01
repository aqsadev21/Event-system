"""The sales catalogue: services, packages (bundles of services) and catering menus.

Three small blueprints live in one module because they are closely related
and each one is short.
"""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import login_required

from app.extensions import db
from app.forms.sales import MenuForm, MenuItemForm, PackageForm, PackageItemForm, ServiceForm
from app.models import Menu, MenuItem, Package, PackageItem, Service
from app.utils import edit_record, fill_model, flash_form_errors, paginate, safe_delete, save

services_bp = Blueprint("services", __name__, url_prefix="/services")
packages_bp = Blueprint("packages", __name__, url_prefix="/packages")
menus_bp = Blueprint("menus", __name__, url_prefix="/menus")


@services_bp.before_request
@packages_bp.before_request
@menus_bp.before_request
@login_required
def require_login():
    pass


# ================================================================ services
@services_bp.route("/")
def index():
    category = request.args.get("category", "")
    stmt = db.select(Service).order_by(Service.category, Service.name)
    if category:
        stmt = stmt.where(Service.category == category)
    return render_template("services/index.html", pagination=paginate(stmt), category=category,
                           categories=Service.CATEGORIES)


@services_bp.route("/create", methods=["GET", "POST"])
def create():
    form = ServiceForm()
    if form.validate_on_submit():
        service = fill_model(Service(), form)
        save(service, "created", f"Service {service.name} created")
        flash("Service added.", "success")
        return redirect(url_for("services.detail", id=service.id))
    return render_template("shared/form.html", form=form, title="Add Service", cancel_url=url_for("services.index"))


@services_bp.route("/<int:id>")
def detail(id):
    return render_template("services/detail.html", service=db.get_or_404(Service, id))


@services_bp.route("/<int:id>/edit", methods=["GET", "POST"])
def edit(id):
    service = db.get_or_404(Service, id)
    form = ServiceForm(obj=service)
    if form.validate_on_submit():
        fill_model(service, form)
        save(service, "updated", f"Service {service.name} updated")
        flash("Service updated.", "success")
        return redirect(url_for("services.detail", id=id))
    return render_template("shared/form.html", form=form, title=f"Edit {service.name}",
                           cancel_url=url_for("services.detail", id=id))


@services_bp.route("/<int:id>/delete", methods=["POST"])
def delete(id):
    service = db.get_or_404(Service, id)
    if safe_delete(service, f"Service {service.name}"):
        return redirect(url_for("services.index"))
    return redirect(url_for("services.detail", id=id))


# ================================================================ packages
@packages_bp.route("/", endpoint="index")
def package_index():
    stmt = db.select(Package).order_by(Package.price)
    return render_template("packages/index.html", pagination=paginate(stmt))


@packages_bp.route("/create", methods=["GET", "POST"], endpoint="create")
def package_create():
    form = PackageForm()
    if form.validate_on_submit():
        package = fill_model(Package(), form)
        save(package, "created", f"Package {package.name} created")
        flash("Package created. Now add the services it includes.", "success")
        return redirect(url_for("packages.detail", id=package.id))
    return render_template("shared/form.html", form=form, title="Create Package", cancel_url=url_for("packages.index"))


@packages_bp.route("/<int:id>", endpoint="detail")
def package_detail(id):
    return render_template("packages/detail.html", package=db.get_or_404(Package, id), item_form=PackageItemForm())


@packages_bp.route("/<int:id>/edit", methods=["GET", "POST"], endpoint="edit")
def package_edit(id):
    package = db.get_or_404(Package, id)
    form = PackageForm(obj=package)
    if form.validate_on_submit():
        fill_model(package, form)
        save(package, "updated", f"Package {package.name} updated")
        flash("Package updated.", "success")
        return redirect(url_for("packages.detail", id=id))
    return render_template("shared/form.html", form=form, title=f"Edit {package.name}",
                           cancel_url=url_for("packages.detail", id=id))


@packages_bp.route("/<int:id>/delete", methods=["POST"], endpoint="delete")
def package_delete(id):
    package = db.get_or_404(Package, id)
    if package.bookings or package.quotations:
        flash("This package is used by quotations or bookings. Mark it inactive instead.", "danger")
        return redirect(url_for("packages.detail", id=id))
    safe_delete(package, f"Package {package.name}")
    return redirect(url_for("packages.index"))


@packages_bp.route("/<int:id>/items", methods=["POST"], endpoint="add_item")
def package_add_item(id):
    package = db.get_or_404(Package, id)
    form = PackageItemForm()
    if form.validate_on_submit():
        if any(i.service_id == form.service_id.data for i in package.items):
            flash("That service is already in the package.", "warning")
        else:
            save(fill_model(PackageItem(package=package), form), "created", f"Service added to {package.name}")
            flash("Service added to package.", "success")
    else:
        flash_form_errors(form)
    return redirect(url_for("packages.detail", id=id))


@packages_bp.route("/<int:id>/items/<int:item_id>/delete", methods=["POST"], endpoint="delete_item")
def package_delete_item(id, item_id):
    item = db.get_or_404(PackageItem, item_id)
    if item.package_id != id:
        abort(404)
    safe_delete(item, f"{item.service.name} from package")
    return redirect(url_for("packages.detail", id=id))


# ================================================================ menus
@menus_bp.route("/", endpoint="index")
def menu_index():
    stmt = db.select(Menu).order_by(Menu.price_per_head)
    return render_template("menus/index.html", pagination=paginate(stmt))


@menus_bp.route("/create", methods=["GET", "POST"], endpoint="create")
def menu_create():
    form = MenuForm()
    if form.validate_on_submit():
        menu = fill_model(Menu(), form)
        save(menu, "created", f"Menu {menu.name} created")
        flash("Menu created. Add its dishes below.", "success")
        return redirect(url_for("menus.detail", id=menu.id))
    return render_template("shared/form.html", form=form, title="Build Menu", cancel_url=url_for("menus.index"))


@menus_bp.route("/<int:id>", endpoint="detail")
def menu_detail(id):
    return render_template("menus/detail.html", menu=db.get_or_404(Menu, id), item_form=MenuItemForm())


@menus_bp.route("/<int:id>/edit", methods=["GET", "POST"], endpoint="edit")
def menu_edit(id):
    menu = db.get_or_404(Menu, id)
    form = MenuForm(obj=menu)
    if form.validate_on_submit():
        fill_model(menu, form)
        save(menu, "updated", f"Menu {menu.name} updated")
        flash("Menu updated.", "success")
        return redirect(url_for("menus.detail", id=id))
    return render_template("shared/form.html", form=form, title=f"Edit {menu.name}",
                           cancel_url=url_for("menus.detail", id=id))


@menus_bp.route("/<int:id>/delete", methods=["POST"], endpoint="delete")
def menu_delete(id):
    menu = db.get_or_404(Menu, id)
    if menu.catering_orders:
        flash("This menu is used by catering orders. Mark it inactive instead.", "danger")
        return redirect(url_for("menus.detail", id=id))
    safe_delete(menu, f"Menu {menu.name}")
    return redirect(url_for("menus.index"))


@menus_bp.route("/<int:id>/items", methods=["POST"], endpoint="add_item")
def menu_add_item(id):
    menu = db.get_or_404(Menu, id)
    form = MenuItemForm()
    if form.validate_on_submit():
        if any(i.name.lower() == form.name.data.lower() for i in menu.items):
            flash("That dish is already on the menu.", "warning")
        else:
            save(fill_model(MenuItem(menu=menu), form), "created", f"Dish added to {menu.name}")
            flash("Dish added.", "success")
    else:
        flash_form_errors(form)
    return redirect(url_for("menus.detail", id=id))


@menus_bp.route("/<int:id>/items/<int:item_id>/delete", methods=["POST"], endpoint="delete_item")
def menu_delete_item(id, item_id):
    item = db.get_or_404(MenuItem, item_id)
    if item.menu_id != id:
        abort(404)
    safe_delete(item, f"Dish {item.name}")
    return redirect(url_for("menus.detail", id=id))


@packages_bp.route("/<int:id>/items/<int:item_id>/edit", methods=["GET", "POST"], endpoint="edit_item")
def package_edit_item(id, item_id):
    item = db.get_or_404(PackageItem, item_id)
    if item.package_id != id:
        abort(404)
    return edit_record(item, PackageItemForm(obj=item), "Package service", url_for("packages.detail", id=id))


@menus_bp.route("/<int:id>/items/<int:item_id>/edit", methods=["GET", "POST"], endpoint="edit_item")
def menu_edit_item(id, item_id):
    item = db.get_or_404(MenuItem, item_id)
    if item.menu_id != id:
        abort(404)
    return edit_record(item, MenuItemForm(obj=item), f"Dish {item.name}", url_for("menus.detail", id=id))
