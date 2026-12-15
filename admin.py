"""Staff catalog management, offline fulfillment, and customer support."""
import secrets
import sqlite3

from datetime import date, timedelta

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from catalog import COLORS, KINDS
from db import get_db, paginate, search_pattern
from media import MAX_IMAGES, read_uploads
from orders import ORDER_LIST, STATUS_LABELS, STATUS_TRANSITIONS, change_status, order_detail, timeline
from security import admin_required
from validation import SLUG, amount

bp = Blueprint("admin", __name__, url_prefix="/admin")
PRODUCT_FIELDS = ("name", "slug", "category_id", "price", "is_active", "kind", "color", "tagline", "description", "specifications", "faq", "material", "dimensions")
REVIEW_STATES = {"pending": "در انتظار بررسی", "published": "منتشر شده", "hidden": "پنهان"}


@bp.get("/")
@admin_required
def dashboard():
    db = get_db()
    counts = db.execute(
        """SELECT (SELECT COUNT(*) FROM orders) AS total_orders,
                  (SELECT COUNT(*) FROM orders WHERE status = 'pending') AS pending,
                  (SELECT COUNT(*) FROM products WHERE is_active = 1) AS active_products,
                  (SELECT COUNT(*) FROM users WHERE is_admin = 0) AS customers,
                  (SELECT COUNT(*) FROM messages WHERE is_read = 0) AS messages"""
    ).fetchone()
    total_revenue = db.execute(
        "SELECT COALESCE(SUM(i.quantity * i.unit_price), 0) FROM order_items i"
    ).fetchone()[0]
    approved_revenue = db.execute(
        """SELECT COALESCE(SUM(i.quantity * i.unit_price), 0)
           FROM order_items i JOIN orders o ON o.id = i.order_id
           WHERE o.status IN ('paid', 'shipped')"""
    ).fetchone()[0]
    status_counts = {
        status: db.execute("SELECT COUNT(*) FROM orders WHERE status = ?", (status,)).fetchone()[0]
        for status in STATUS_LABELS
    }
    status_colors = {
        "pending": "#d9a066", "paid": "#6f8f6b", "shipped": "#a7c4a0", "cancelled": "#b8b0a5",
    }
    status_total = sum(status_counts.values()) or 1
    status_segments = []
    cursor = 0.0
    stops = []
    for status, label in STATUS_LABELS.items():
        count = status_counts[status]
        percent = count / status_total * 100
        status_segments.append({"label": label, "color": status_colors.get(status, "#ccc"), "count": count, "percent": percent})
        stops.append(f"{status_colors.get(status, '#ccc')} {cursor:.2f}% {cursor + percent:.2f}%")
        cursor += percent
    donut_style = "conic-gradient(" + ", ".join(stops) + ")" if stops else "conic-gradient(#eee 0 100%)"
    days = [date.today() - timedelta(days=13 - index) for index in range(14)]
    order_counts = {
        row[0]: row[1] for row in db.execute(
            "SELECT substr(created_at, 1, 10), COUNT(*) FROM orders GROUP BY substr(created_at, 1, 10)"
        )
    }
    revenue_counts = {
        row[0]: row[1] for row in db.execute(
            """SELECT substr(o.created_at, 1, 10), COALESCE(SUM(i.quantity * i.unit_price), 0)
               FROM orders o LEFT JOIN order_items i ON i.order_id = o.id
               GROUP BY substr(o.created_at, 1, 10)"""
        )
    }
    trend_labels = [f"{day.month}/{day.day}" for day in days]
    trend_values = [order_counts.get(day.isoformat(), 0) for day in days]
    revenue_values = [revenue_counts.get(day.isoformat(), 0) for day in days]
    max_trend = max(max(trend_values, default=0), 1)
    max_revenue = max(max(revenue_values, default=0), 1)
    chart_width = 560
    chart_height = 180
    trend_points = []
    for index, value in enumerate(trend_values):
        x = 24 + index * (chart_width - 48) / 13
        y = chart_height - 24 - (value / max_trend) * (chart_height - 48)
        trend_points.append(f"{x:.1f},{y:.1f}")
    trend_polyline = " ".join(trend_points)
    area_points = trend_polyline + f" {24 + 13 * (chart_width - 48) / 13:.1f},{chart_height - 24} 24,{chart_height - 24}"
    recent = db.execute(ORDER_LIST + " ORDER BY o.id DESC LIMIT 6").fetchall()
    return render_template(
        "admin/dashboard.html", counts=counts, total_revenue=total_revenue,
        approved_revenue=approved_revenue, status_segments=status_segments,
        donut_style=donut_style, trend_labels=trend_labels,
        trend_values=trend_values, trend_polyline=trend_polyline,
        area_points=area_points, max_trend=max_trend, revenue_values=revenue_values,
        max_revenue=max_revenue, recent=recent,
    )


@bp.get("/<any(products, orders, users, categories, reviews, messages):section>")
@admin_required
def listing(section):
    db = get_db()
    query = request.args.get("q", "").strip()[:100]
    status = request.args.get("status", "")
    pattern = search_pattern(query)
    page = request.args.get("page", 1, type=int)

    if section == "products":
        sql = "SELECT * FROM catalog_products WHERE (name LIKE ? ESCAPE '!' OR slug LIKE ? ESCAPE '!')"
        params = [pattern, pattern]
        if status in ("active", "hidden"):
            sql += " AND is_active = ?"
            params.append(int(status == "active"))
        result = paginate(db, sql, params, "id DESC", page)
    elif section == "orders":
        sql = ORDER_LIST + " WHERE (CAST(o.id AS TEXT) LIKE ? ESCAPE '!' OR u.name LIKE ? ESCAPE '!' OR u.email LIKE ? ESCAPE '!')"
        order_search = query.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")).removeprefix("#")
        params = [search_pattern(order_search) if order_search else pattern, pattern, pattern]
        if status in STATUS_LABELS:
            sql += " AND o.status = ?"
            params.append(status)
        result = paginate(db, sql, params, "o.id DESC", page)
    elif section == "users":
        sql = """SELECT id, name, email, is_admin, created_at FROM users
                 WHERE (name LIKE ? ESCAPE '!' OR email LIKE ? ESCAPE '!')"""
        params = [pattern, pattern]
        if status in ("customer", "admin"):
            sql += " AND is_admin = ?"
            params.append(int(status == "admin"))
        result = paginate(db, sql, params, "id DESC", page)
    elif section == "categories":
        sql = """SELECT c.*, (SELECT COUNT(*) FROM products WHERE category_id = c.id) AS product_count
                 FROM categories c WHERE c.name LIKE ? ESCAPE '!'"""
        result = paginate(db, sql, (pattern,), "home_slot IS NULL, home_slot, id", page)
    elif section == "reviews":
        sql = """SELECT r.*, p.name AS product, u.name AS customer
                 FROM reviews r JOIN products p ON p.id = r.product_id JOIN users u ON u.id = r.user_id
                 WHERE (p.name LIKE ? ESCAPE '!' OR r.body LIKE ? ESCAPE '!')"""
        params = [pattern, pattern]
        if status in REVIEW_STATES:
            sql += " AND r.state = ?"
            params.append(status)
        result = paginate(db, sql, params, "r.id DESC", page)
    else:
        sql = """SELECT id, name, email, subject, is_read, created_at FROM messages
                 WHERE (subject LIKE ? ESCAPE '!' OR name LIKE ? ESCAPE '!' OR email LIKE ? ESCAPE '!')"""
        params = [pattern, pattern, pattern]
        if status in ("read", "unread"):
            sql += " AND is_read = ?"
            params.append(int(status == "read"))
        result = paginate(db, sql, params, "id DESC", page)

    return render_template(f"admin/{section}.html", result=result, query=query, status=status,
                           review_states=REVIEW_STATES)


@bp.route("/products/new", methods=("GET", "POST"))
@bp.route("/products/<int:product_id>", methods=("GET", "POST"))
@admin_required
def product(product_id=None):
    db = get_db()
    product = None
    if product_id is not None:
        product = db.execute("SELECT * FROM catalog_products WHERE id = ?", (product_id,)).fetchone()
        if product is None:
            abort(404)
    categories = db.execute("SELECT id, name FROM categories ORDER BY name").fetchall()
    fields = {name: "" for name in PRODUCT_FIELDS}
    fields["is_active"] = "1"
    if product:
        fields.update({key: str(product[key]) if product[key] is not None else "" for key in fields})
    error = None
    if request.method == "POST":
        fields = {key: request.form.get(key, value).strip() for key, value in fields.items()}
        try:
            values = _product_values(fields, categories)
            pictures = read_uploads()
            with db:
                db.execute("BEGIN IMMEDIATE")
                if product_id is None:
                    product_id =                         db.execute(
                        """INSERT INTO products
                           (name, slug, category_id, price, is_active, kind, color, tagline, description,
                            specifications, faq, image, material, dimensions)
                           VALUES (:name, :slug, :category_id, :price, :is_active, :kind, :color, :tagline,
                                   :description, :specifications, :faq, '', :material, :dimensions)""",
                        values,
                    ).lastrowid
                else:
                        db.execute(
                            """UPDATE products SET name = :name, slug = :slug, category_id = :category_id,
                                   price = :price, is_active = :is_active, kind = :kind, color = :color,
                                   tagline = :tagline, description = :description,
                                   specifications = :specifications, faq = :faq,
                                   material = :material, dimensions = :dimensions WHERE id = :id""",
                        dict(values, id=product_id),
                    )
                existing = db.execute(
                    "SELECT COUNT(*) FROM product_media WHERE product_id = ?", (product_id,)
                ).fetchone()[0]
                if existing + len(pictures) > MAX_IMAGES:
                    raise ValueError("حداکثر ۶ تصویر برای هر محصول مجاز است. ابتدا یک تصویر را حذف کنید.")
                db.executemany(
                    "INSERT INTO product_media (product_id, image_data) VALUES (?, ?)",
                    [(product_id, picture) for picture in pictures],
                )
        except ValueError as exc:
            error = str(exc)
        except sqlite3.IntegrityError:
            error = "نشانی محصول تکراری است یا دستهٔ انتخاب‌شده دیگر وجود ندارد."
        else:
            flash("محصول ذخیره شد.")
            return redirect(url_for("admin.product", product_id=product_id))
    photographs = db.execute(
        "SELECT id, is_visible FROM product_media WHERE product_id = ? ORDER BY is_visible DESC, is_cover DESC, id",
        (product["id"],),
    ).fetchall() if product else []
    return render_template("admin/product.html", product=product, fields=fields, choices=categories,
                           photos=photographs, error=error, kinds=KINDS, colors=COLORS), 400 if error else 200


def _product_values(fields, categories):
    if not 1 <= len(fields["name"]) <= 100:
        raise ValueError("نام محصول باید بین ۱ تا ۱۰۰ نویسه باشد.")
    slug = fields["slug"] or "product-" + secrets.token_hex(4)
    if len(slug) > 80 or not SLUG.fullmatch(slug):
        raise ValueError("نشانی محصول فقط حروف لاتین کوچک، عدد و خط تیره می‌پذیرد.")
    if fields["category_id"] not in {str(category["id"]) for category in categories}:
        raise ValueError("یک دستهٔ معتبر انتخاب کنید.")
    if fields["is_active"] not in ("0", "1"):
        raise ValueError("وضعیت نمایش محصول معتبر نیست.")
    if fields["kind"] not in ("", *KINDS) or fields["color"] not in ("", *COLORS):
        raise ValueError("نوع محصول یا رنگ انتخاب‌شده معتبر نیست.")
    for key, limit in (("tagline", 160), ("description", 4000), ("specifications", 2000), ("faq", 2000), ("material", 120), ("dimensions", 120)):
        if len(fields[key]) > limit:
            raise ValueError("طول عنوان کوتاه، توضیحات، مشخصات یا سؤالات بیش از حد مجاز است.")
    return dict(fields, slug=slug, price=amount(fields["price"]))


@bp.post("/products/<int:product_id>/images/<int:image_id>")
@admin_required
def product_image(product_id, image_id):
    db = get_db()
    action = request.form.get("action")
    with db:
        db.execute("BEGIN IMMEDIATE")
        image = db.execute(
            "SELECT is_visible FROM product_media WHERE id = ? AND product_id = ?", (image_id, product_id)
        ).fetchone()
        if image is None:
            abort(404)
        if action == "cover" and image["is_visible"]:
            db.execute("UPDATE product_media SET is_cover = 0 WHERE product_id = ? AND is_cover = 1", (product_id,))
            db.execute("UPDATE product_media SET is_cover = 1 WHERE id = ?", (image_id,))
        elif action == "hide":
            db.execute("UPDATE product_media SET is_visible = 0, is_cover = 0 WHERE id = ?", (image_id,))
        elif action == "show":
            db.execute("UPDATE product_media SET is_visible = 1 WHERE id = ?", (image_id,))
        elif action == "remove":
            db.execute("DELETE FROM product_media WHERE id = ?", (image_id,))
        else:
            abort(400)
    flash("تصاویر محصول به‌روز شد.")
    return redirect(url_for("admin.product", product_id=product_id, _anchor="images"))


@bp.route("/categories/new", methods=("GET", "POST"))
@bp.route("/categories/<int:category_id>", methods=("GET", "POST"))
@admin_required
def category(category_id=None):
    db = get_db()
    category = None
    if category_id is not None:
        category = db.execute("SELECT * FROM categories WHERE id = ?", (category_id,)).fetchone()
        if category is None:
            abort(404)
    fields = {key: str(category[key] or "") if category else "" for key in ("name", "slug", "home_slot")}
    error = None
    if request.method == "POST":
        fields = {key: request.form.get(key, "").strip() for key in fields}
        slug = fields["slug"] or "category-" + secrets.token_hex(4)
        slot = fields["home_slot"]
        if (not 1 <= len(fields["name"]) <= 80 or len(slug) > 80 or not SLUG.fullmatch(slug)
                or slot not in ("", "1", "2", "3", "4")):
            error = "نام معتبر، نشانی با حروف لاتین کوچک و جایگاه ۱ تا ۴ وارد کنید."
        else:
            try:
                with db:
                    if category is None:
                        db.execute("INSERT INTO categories (name, slug, home_slot) VALUES (?, ?, ?)",
                                   (fields["name"], slug, slot or None))
                    else:
                        db.execute("UPDATE categories SET name = ?, slug = ?, home_slot = ? WHERE id = ?",
                                   (fields["name"], slug, slot or None, category_id))
            except sqlite3.IntegrityError:
                error = "نشانی یا جایگاه خانه قبلاً به دستهٔ دیگری اختصاص داده شده است."
            else:
                flash("دسته ذخیره شد.")
                return redirect(url_for("admin.listing", section="categories"))
    used_slots = {str(row["home_slot"]): row["name"] for row in db.execute(
        "SELECT name, home_slot FROM categories WHERE home_slot IS NOT NULL AND id IS NOT ?", (category_id,)
    )}
    has_products = category and db.execute("SELECT 1 FROM products WHERE category_id = ? LIMIT 1", (category_id,)).fetchone()
    return render_template("admin/category.html", category=category, fields=fields,
                           error=error, used_slots=used_slots, has_products=has_products), 400 if error else 200


@bp.post("/categories/<int:category_id>/remove")
@admin_required
def remove_category(category_id):
    with get_db() as db:
        deleted = db.execute(
            "DELETE FROM categories WHERE id = ? AND NOT EXISTS (SELECT 1 FROM products WHERE category_id = ?)",
            (category_id, category_id),
        )
    if deleted.rowcount:
        flash("دستهٔ خالی حذف شد.")
    else:
        flash("فقط دستهٔ بدون محصول قابل حذف است.", "error")
    return redirect(url_for("admin.listing", section="categories"))


@bp.route("/orders/<int:order_id>", methods=("GET", "POST"))
@admin_required
def order(order_id):
    db = get_db()
    order, items, total = order_detail(db, order_id)
    transitions = STATUS_TRANSITIONS[order["status"]]
    if request.method == "POST":
        status = request.form.get("status")
        tracking = request.form.get("tracking", "").strip()
        if status not in transitions or request.form.get("previous") != order["status"]:
            abort(409)
        if len(tracking) > 80 or (tracking and status != "shipped"):
            flash("کد پیگیری اختیاری و فقط برای وضعیت «ارسال شد» است.", "error")
        else:
            change_status(db, order_id, order["status"], status, tracking)
            flash("وضعیت سفارش به‌روز شد.")
        return redirect(url_for("admin.order", order_id=order_id))
    return render_template("admin/order.html", order=order, items=items, total=total,
                           events=timeline(db, order_id), transitions=transitions)


@bp.get("/users/<int:user_id>")
@admin_required
def user(user_id):
    db = get_db()
    user = db.execute(
        "SELECT id, name, email, phone, address, is_admin, created_at FROM users WHERE id = ?", (user_id,)
    ).fetchone()
    if user is None:
        abort(404)
    result = paginate(db, ORDER_LIST + " WHERE o.user_id = ?", (user_id,), "o.id DESC",
                      request.args.get("page", 1, type=int))
    return render_template("admin/user.html", customer=user, result=result)


@bp.post("/reviews/<int:review_id>")
@admin_required
def moderate_review(review_id):
    state = request.form.get("state")
    if state not in ("published", "hidden"):
        abort(400)
    with get_db() as db:
        updated = db.execute(
            "UPDATE reviews SET state = ?, version = version + 1 WHERE id = ? AND version = ?",
            (state, review_id, request.form.get("version", type=int)),
        )
        if not updated.rowcount:
            abort(409)
    flash("وضعیت دیدگاه ذخیره شد.")
    return redirect(url_for("admin.listing", section="reviews"))


@bp.route("/messages/<int:message_id>", methods=("GET", "POST"))
@admin_required
def message(message_id):
    db = get_db()
    message = db.execute("SELECT * FROM messages WHERE id = ?", (message_id,)).fetchone()
    if message is None:
        abort(404)
    if request.method == "POST":
        state = request.form.get("read")
        if state not in ("0", "1"):
            abort(400)
        with db:
            db.execute("UPDATE messages SET is_read = ? WHERE id = ?", (state, message_id))
        return redirect(url_for("admin.message", message_id=message_id))
    return render_template("admin/message.html", message=message)
