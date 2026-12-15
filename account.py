from flask import Blueprint, abort, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from db import get_db, paginate
from orders import ORDER_LIST, change_status, order_detail, timeline
from security import login_required
from validation import valid_password

bp = Blueprint("account", __name__, url_prefix="/account")


@bp.get("/")
@login_required
def dashboard():
    result = paginate(
        get_db(), ORDER_LIST + " WHERE o.user_id = ?", (g.user["id"],),
        "o.id DESC", request.args.get("page", 1, type=int), per_page=12,
    )
    return render_template("account/dashboard.html", result=result)


@bp.route("/orders/<int:order_id>", methods=("GET", "POST"))
@login_required
def order(order_id):
    db = get_db()
    order, items, total = order_detail(db, order_id, g.user["id"])
    if request.method == "POST":
        if request.form.get("action") != "cancel" or order["status"] != "pending":
            abort(409)
        change_status(db, order_id, "pending", "cancelled")
        flash("سفارش لغو شد.")
        return redirect(url_for("account.order", order_id=order_id))
    return render_template("account/order.html", order=order, items=items, total=total,
                           events=timeline(db, order_id))


@bp.route("/profile", methods=("GET", "POST"))
@login_required
def profile():
    fields = {key: g.user[key] for key in ("name", "phone", "address")}
    error = None
    if request.method == "POST":
        fields = {key: request.form.get(key, "").strip() for key in fields}
        if not 1 <= len(fields["name"]) <= 80 or len(fields["phone"]) > 32 or len(fields["address"]) > 500:
            error = "نام، شمارهٔ تماس و نشانی را در محدودهٔ مشخص‌شده وارد کنید."
        else:
            with get_db() as db:
                db.execute(
                    "UPDATE users SET name = :name, phone = :phone, address = :address WHERE id = :id",
                    dict(fields, id=g.user["id"]),
                )
            flash("مشخصات شما ذخیره شد.")
            return redirect(url_for("account.profile"))
    return render_template("account/profile.html", fields=fields, error=error)


@bp.route("/password", methods=("GET", "POST"))
@login_required
def password():
    error = None
    if request.method == "POST":
        current = request.form.get("current", "")
        new = request.form.get("password", "")
        if not check_password_hash(g.user["password_hash"], current):
            error = "رمز عبور فعلی درست نیست."
        elif not valid_password(new) or new != request.form.get("confirm"):
            error = "دو ورودی رمز جدید باید یکسان و ۸ تا ۱۲۸ نویسه باشند."
        else:
            with get_db() as db:
                updated = db.execute(
                    """UPDATE users SET password_hash = ?, auth_version = auth_version + 1
                       WHERE id = ? AND auth_version = ?""",
                    (generate_password_hash(new), g.user["id"], g.user["auth_version"]),
                )
                if not updated.rowcount:
                    abort(409)
            session["auth_version"] = g.user["auth_version"] + 1
            flash("رمز عبور تغییر کرد. نشست‌های دیگر بسته شدند.")
            return redirect(url_for("account.password"))
    return render_template("account/password.html", error=error)
