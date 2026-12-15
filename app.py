import os
from pathlib import Path

from flask import Flask, render_template, session

import account
import admin
import auth
import cart
import catalog
import content
import media
from db import close_db, get_db, init_db
from orders import STATUS_LABELS
from security import init_security

FA_DIGITS = str.maketrans("0123456789,", "۰۱۲۳۴۵۶۷۸۹٬")


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        DATABASE=os.environ.get("BAMDAD_DATABASE") or str(Path(app.root_path) / "shop.db"),
        MAX_CONTENT_LENGTH=20 * 1024 * 1024,
    )
    app.config.update(config or {})
    app.teardown_appcontext(close_db)
    with app.app_context():
        init_db()
    init_security(app)
    for module in (auth, account, admin, cart, media):
        app.register_blueprint(module.bp)
    app.add_url_rule("/", view_func=catalog.home)
    app.add_url_rule("/products", view_func=catalog.products)
    app.add_url_rule("/products/<slug>", view_func=catalog.product, methods=("GET", "POST"))
    app.add_url_rule("/<any(about, blog, guide, terms, privacy):name>", view_func=content.page)
    app.add_url_rule("/contact", view_func=content.page, defaults={"name": "contact"}, methods=("GET", "POST"))

    @app.template_filter("fa")
    def fa(value):
        return str(value).translate(FA_DIGITS)

    @app.template_filter("toman")
    def toman(value):
        return "قیمت ثبت نشده" if value is None else fa(f"{value:,}") + " تومان"

    @app.context_processor
    def nav():
        categories = get_db().execute(
            """SELECT c.id, c.slug, c.name FROM categories c
               WHERE c.home_slot IS NOT NULL
                  OR EXISTS (SELECT 1 FROM products p WHERE p.category_id = c.id AND p.is_active = 1)
               ORDER BY c.home_slot IS NULL, c.home_slot, c.name"""
        ).fetchall()
        return {
            "categories": categories,
            "cart_count": sum(session.get("cart", {}).values()),
            "status_labels": STATUS_LABELS,
            "atlas": media.ATLAS,
        }

    def friendly_error(error):
        messages = {
            400: ("درخواست نامعتبر", "صفحه را دوباره باز کنید و سپس تلاش کنید."),
            403: ("دسترسی ندارید", "این بخش برای حساب شما در دسترس نیست."),
            404: ("صفحه پیدا نشد", "ممکن است نشانی تغییر کرده باشد یا محصول دیگر نمایش داده نشود."),
            409: ("اطلاعات تغییر کرده است", "به صفحهٔ قبل برگردید و پس از بارگذاری دوباره تلاش کنید."),
            413: ("فایل بیش از حد بزرگ است", "تصاویر کوچک‌تر انتخاب کنید و دوباره تلاش کنید."),
        }
        title, message = messages[error.code]
        return render_template("error.html", title=title, message=message), error.code

    for code in (400, 403, 404, 409, 413):
        app.register_error_handler(code, friendly_error)
    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5051)
