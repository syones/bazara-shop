from flask import abort, flash, g, redirect, render_template, request, url_for

from db import get_db, paginate, search_pattern
from media import references

KINDS = {
    "pen": "خودکار", "pencil": "مداد", "notebook": "دفتر", "brush": "قلم‌مو",
    "color": "رنگ و ماژیک", "clip": "گیره و چسب", "eraser": "پاک‌کن",
    "sharpener": "تراش", "bag": "کیسه و ساک", "box": "جعبه",
}
COLORS = {
    "black": ("مشکی", "#3b3532"), "blue": ("آبی", "#8d97ab"),
    "terracotta": ("آجری", "#c76550"), "green": ("سبز", "#7e9b7c"),
}
PRICE_RANGES = {
    "low": ("زیر ۵۰ هزار تومان", None, 50_000),
    "mid": ("۵۰ تا ۱۵۰ هزار تومان", 50_000, 150_000),
    "high": ("بیشتر از ۱۵۰ هزار تومان", 150_000, None),
}
SORTS = {
    "newest": ("جدیدترین", "id DESC"),
    "low": ("کمترین قیمت", "price IS NULL, price, id"),
    "high": ("بیشترین قیمت", "price IS NULL, price DESC, id"),
}
DISPLAYS = {12: "۱۲", 24: "۲۴"}


def home():
    featured = get_db().execute(
        """SELECT c.*, p.photo
           FROM categories c LEFT JOIN catalog_products p ON p.id = (
               SELECT id FROM products WHERE is_active = 1 AND category_id = c.id
               ORDER BY featured_order IS NULL, featured_order, id LIMIT 1
           )
           WHERE c.home_slot IS NOT NULL ORDER BY c.home_slot"""
    ).fetchall()
    return render_template("home.html", featured=featured)


def products():
    db = get_db()
    args = request.args
    filters = {
        "q": args.get("q", "").strip()[:100],
        "category": args.get("category", "").strip(),
        "kind": [value for value in args.getlist("kind") if value in KINDS],
        "color": [value for value in args.getlist("color") if value in COLORS],
        "price": [value for value in args.getlist("price") if value in PRICE_RANGES],
        "available": args.get("available", ""),
        "sort": args.get("sort", "newest"),
        "display": args.get("display", "12"),
    }
    if filters["sort"] not in SORTS:
        filters["sort"] = "newest"
    if args.get("display", type=int) not in DISPLAYS:
        filters["display"] = "12"
    sort = SORTS[filters["sort"]][1]
    sql = "SELECT * FROM catalog_products WHERE is_active = 1"
    params = []
    if filters["q"]:
        name = "replace(replace(replace(name, 'ي', 'ی'), 'ك', 'ک'), char(8204), ' ')"
        query = filters["q"].translate(str.maketrans("يك‌", "یک "))
        sql += f" AND ({name} LIKE ? ESCAPE '!' OR slug LIKE ? ESCAPE '!')"
        params.extend((search_pattern(query), search_pattern(query)))
    if filters["category"]:
        sql += " AND category_slug = ?"
        params.append(filters["category"])
    if filters["available"] == "1":
        sql += " AND price IS NOT NULL"
    if filters["kind"]:
        sql += f" AND kind IN ({', '.join('?' for _ in filters['kind'])})"
        params.extend(filters["kind"])
    if filters["color"]:
        sql += f" AND color IN ({', '.join('?' for _ in filters['color'])})"
        params.extend(filters["color"])
    if filters["price"]:
        ranges = []
        for key in filters["price"]:
            _, low, high = PRICE_RANGES[key]
            if low is not None and high is not None:
                ranges.append("(price BETWEEN ? AND ?)")
                params.extend((low, high))
            elif low is not None:
                ranges.append("price >= ?")
                params.append(low)
            else:
                ranges.append("price < ?")
                params.append(high)
        sql += " AND price IS NOT NULL AND (" + " OR ".join(ranges) + ")"
    per_page = int(filters["display"])
    result = paginate(db, sql, params, sort, args.get("page", 1, type=int), per_page=per_page)
    has_filters = bool(
        filters["q"] or filters["kind"] or filters["color"] or filters["price"]
        or filters["available"] or filters["sort"] != "newest" or filters["display"] != "12"
    )
    category = db.execute("SELECT name FROM categories WHERE slug = ?", (filters["category"],)).fetchone() \
        if filters["category"] else None
    scoped = "SELECT DISTINCT kind, color FROM products WHERE is_active = 1"
    scoped_params = []
    if filters["category"]:
        scoped += " AND category_id = (SELECT id FROM categories WHERE slug = ?)"
        scoped_params.append(filters["category"])
    available = db.execute(scoped, scoped_params).fetchall()
    kind_options = [(key, KINDS[key]) for key in KINDS if any(row["kind"] == key for row in available)]
    color_options = [(key, *COLORS[key]) for key in COLORS if any(row["color"] == key for row in available)]
    return render_template(
        "products.html", result=result, filters=filters, sorts=SORTS, displays=DISPLAYS,
        price_ranges=PRICE_RANGES, kind_options=kind_options, color_options=color_options,
        heading=category["name"] if category else "همهٔ محصولات", has_filters=has_filters,
    )


def _can_review(db, product_id):
    return g.user and db.execute(
        """SELECT 1 FROM order_items i JOIN orders o ON o.id = i.order_id
           WHERE i.product_id = ? AND o.user_id = ? AND o.status = 'shipped' LIMIT 1""",
        (product_id, g.user["id"]),
    ).fetchone() is not None


def product(slug):
    db = get_db()
    product = db.execute("SELECT * FROM catalog_products WHERE slug = ? AND is_active = 1", (slug,)).fetchone()
    if product is None:
        abort(404)
    product_id = product["id"]
    may_review = _can_review(db, product_id)
    if request.method == "POST":
        if not may_review:
            abort(403)
        rating = request.form.get("rating", type=int)
        body = request.form.get("body", "").strip()
        if rating not in range(1, 6) or not 1 <= len(body) <= 1000:
            flash("برای ثبت نظر، امتیاز ۱ تا ۵ و متن کوتاه وارد کنید.", "error")
        else:
            with db:
                db.execute(
                    """INSERT INTO reviews (product_id, user_id, rating, body) VALUES (?, ?, ?, ?)
                       ON CONFLICT(product_id, user_id) DO UPDATE SET rating = excluded.rating,
                           body = excluded.body, state = 'pending', version = reviews.version + 1,
                           created_at = CURRENT_TIMESTAMP""",
                    (product_id, g.user["id"], rating, body),
                )
            flash("دیدگاه شما برای بررسی ثبت شد.")
        return redirect(url_for("product", slug=slug, tab="reviews", _anchor="product-information"))
    reviews = db.execute(
        """SELECT r.rating, r.body, r.created_at, u.name FROM reviews r JOIN users u ON u.id = r.user_id
           WHERE r.product_id = ? AND r.state = 'published' ORDER BY r.created_at DESC, r.id DESC""",
        (product_id,),
    ).fetchall()
    my_review = None
    if may_review:
        my_review = db.execute(
            "SELECT rating, body, state FROM reviews WHERE product_id = ? AND user_id = ?",
            (product_id, g.user["id"]),
        ).fetchone()
    return render_template(
        "product.html", p=product, photos=references(db, product), reviews=reviews,
        may_review=may_review, my_review=my_review, tab=request.args.get("tab", "description"),
        kind_label=KINDS.get(product["kind"], ""),
    )
