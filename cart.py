"""Session cart and atomic checkout without online payment."""
import secrets

from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for

from db import get_db
from orders import order_detail
from security import login_required

bp = Blueprint("cart", __name__, url_prefix="/cart")
MAX_QUANTITY = 99
MAX_LINES = 30


def cart_items(db):
    items = []
    for product_id, quantity in session.get("cart", {}).items():
        product = db.execute(
            "SELECT id, slug, name, price, is_active, photo FROM catalog_products WHERE id = ?", (product_id,)
        ).fetchone()
        price = product["price"] if product and product["is_active"] else None
        items.append({
            "id": product_id, "quantity": quantity, "product": product,
            "subtotal": price * quantity if price is not None else None,
        })
    return items


def total(items):
    return sum(item["subtotal"] or 0 for item in items)


def purchasable(items):
    return bool(items) and all(item["subtotal"] is not None for item in items)


@bp.get("/")
def view():
    items = cart_items(get_db())
    return render_template("cart.html", items=items, total=total(items), ready=purchasable(items))


@bp.get("/success/<int:order_id>")
@login_required
def success(order_id):
    order, items, total = order_detail(get_db(), order_id, g.user["id"])
    return render_template("order_success.html", order=order, items=items, total=total)


@bp.post("/add/<int:product_id>")
def add(product_id):
    product = get_db().execute("SELECT price, is_active FROM products WHERE id = ?", (product_id,)).fetchone()
    cart = session.get("cart", {})
    key = str(product_id)
    quantity = request.form.get("quantity", type=int) if "quantity" in request.form else 1
    if not product or not product["is_active"] or product["price"] is None:
        flash("این محصول برای سفارش در دسترس نیست.", "error")
    elif quantity is None or not 1 <= quantity <= MAX_QUANTITY:
        flash("تعداد باید بین ۱ تا ۹۹ باشد.", "error")
    elif cart.get(key, 0) + quantity > MAX_QUANTITY or (key not in cart and len(cart) >= MAX_LINES):
        flash("سبد خرید به حداکثر ظرفیت رسیده است.", "error")
    else:
        cart[key] = cart.get(key, 0) + quantity
        session["cart"] = cart
        flash("محصول به سبد خرید اضافه شد.")
    return redirect(url_for("cart.view"))


@bp.post("/update/<int:product_id>")
def update(product_id):
    key = str(product_id)
    cart = session.get("cart", {})
    quantity = 0 if request.form.get("action") == "remove" else request.form.get("quantity", type=int)
    if key in cart:
        if quantity == 0:
            del cart[key]
        elif quantity is not None and 1 <= quantity <= MAX_QUANTITY:
            cart[key] = quantity
        else:
            flash("تعداد باید بین ۱ تا ۹۹ باشد.", "error")
        session["cart"] = cart
    return redirect(url_for("cart.view"))


def quote(items):
    return [[item["id"], item["quantity"], item["subtotal"]] for item in items]


def checkout_page(items, key, fields, error=None):
    return render_template("checkout.html", items=items, total=total(items), key=key, fields=fields, error=error)


@bp.route("/checkout", methods=["GET", "POST"])
@login_required
def checkout():
    db = get_db()
    user_id = g.user["id"]
    fields = {"recipient": g.user["name"], "phone": g.user["phone"], "address": g.user["address"]}
    if request.method == "POST":
        key = request.form.get("checkout_key", "")
        fields = {name: request.form.get(name, default).strip() for name, default in fields.items()}
        confirmation = session.get("checkout", {})
        with db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT order_id FROM checkout_requests WHERE token = ? AND user_id = ?", (key, user_id)
            ).fetchone()
            if existing:
                if key == confirmation.get("key"):
                    session.pop("cart", None)
                    session.pop("checkout", None)
                return redirect(url_for("cart.success", order_id=existing["order_id"]))
            items = cart_items(db)
            if (not key or key != confirmation.get("key") or not purchasable(items)
                    or quote(items) != confirmation.get("quote")):
                flash("سبد خرید یا قیمت تغییر کرده است. لطفاً آن را دوباره بررسی کنید.", "error")
                return redirect(url_for("cart.view"))
            if not (1 <= len(fields["address"]) <= 500 and 1 <= len(fields["recipient"]) <= 80
                    and len(fields["phone"]) <= 32):
                return checkout_page(
                    items, key, fields, "نام و نشانی تحویل را وارد کنید و طول شمارهٔ تماس را بررسی کنید."
                ), 400
            order_id = db.execute(
                """INSERT INTO orders (user_id, address, recipient, phone)
                   VALUES (:user_id, :address, :recipient, :phone)""",
                dict(fields, user_id=user_id),
            ).lastrowid
            db.executemany(
                """INSERT INTO order_items (order_id, product_id, quantity, unit_price, product_name)
                   VALUES (?, ?, ?, ?, ?)""",
                [(order_id, item["id"], item["quantity"], item["product"]["price"], item["product"]["name"])
                 for item in items],
            )
            db.execute("INSERT INTO checkout_requests VALUES (?, ?, ?)", (key, user_id, order_id))
            db.execute("INSERT INTO order_events (order_id, status) VALUES (?, 'pending')", (order_id,))
        session.pop("cart", None)
        session.pop("checkout", None)
        flash("سفارش شما با موفقیت ثبت شد.")
        return redirect(url_for("cart.success", order_id=order_id))

    items = cart_items(db)
    if not purchasable(items):
        return redirect(url_for("cart.view"))
    current_quote = quote(items)
    confirmation = session.get("checkout", {})
    if confirmation.get("quote") != current_quote:
        confirmation = {"key": secrets.token_hex(16), "quote": current_quote}
        session["checkout"] = confirmation
    return checkout_page(items, confirmation["key"], fields)
