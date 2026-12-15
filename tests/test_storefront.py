from io import BytesIO
from pathlib import Path
import sqlite3

from app import create_app
from auth import add_user
from db import get_db
from test_accounts import post

ROOT = Path(__file__).resolve().parents[1]


def make_app(tmp_path):
    return create_app({"DATABASE": str(tmp_path / "store.db"), "SECRET_KEY": "test", "TESTING": True})


def staff_client(app):
    with app.app_context():
        add_user("staff@example.com", "staff1234", "Staff", is_admin=1)
    client = app.test_client()
    post(client, "/login", email="staff@example.com", password="staff1234")
    return client


def test_header_and_drawer_navigation(tmp_path):
    app = make_app(tmp_path)
    guest = app.test_client()
    for path in ("/", "/products", "/contact", "/cart/", "/login", "/missing"):
        page = guest.get(path).get_data(as_text=True)
        header, drawer = page.split('<dialog id="site-menu"')
        drawer = drawer.split("</dialog>")[0]
        assert 'aria-controls="site-menu"' in header and 'aria-expanded="false"' in header
        assert 'aria-label="بستن منو"' in drawer and 'role="search"' in drawer
        for section in (header, drawer):
            for destination in ("/", "/products", "/about", "/contact", "/cart/", "/login"):
                assert f'href="{destination}"' in section
            assert 'href="/admin/"' not in section

    products = guest.get("/products?category=pens-pencils&q=pen").get_data(as_text=True)
    drawer = products.split('<dialog id="site-menu"')[1].split("</dialog>")[0]
    assert 'value="pen"' in drawer
    assert 'href="/products?category=pens-pencils" aria-current="page"' in drawer
    assert drawer.count('aria-current="page"') == 1
    assert "بازآرا" in products and "ایده‌های بزرگ از چیزهای کوچک آغاز می‌شوند" in products


def test_header_and_drawer_reflect_session(tmp_path):
    app = make_app(tmp_path)
    staff = staff_client(app)
    with app.app_context():
        product_id = get_db().execute("SELECT id FROM products WHERE slug = ?", ("classic-black-pencil",)).fetchone()[0]
    post(staff, f"/cart/add/{product_id}", quantity=2)
    navigation = staff.get("/").get_data(as_text=True).split("</dialog>")[0]
    for section in navigation.split('<dialog id="site-menu"'):
        assert 'href="/admin/"' in section and 'href="/account/"' in section
        assert 'href="/login"' not in section
        assert 'class="cart-count">۲</span>' in section


def test_mobile_filters_and_admin_rows(tmp_path):
    app = make_app(tmp_path)
    guest = app.test_client()
    products = guest.get("/products").get_data(as_text=True)
    assert "data-responsive-filters open" in products
    assert "data-invalid" not in products

    staff = staff_client(app)
    for section, label in (("products", "قیمت"), ("categories", "جایگاه خانه"), ("users", "نوع حساب")):
        page = staff.get(f"/admin/{section}").get_data(as_text=True)
        assert 'class="record-title"' in page
        assert f'data-label="{label}"' in page
        assert 'class="sr-only"' in page


def test_catalog_filters_and_support(tmp_path):
    app = make_app(tmp_path)
    guest = app.test_client()

    home = guest.get("/").get_data(as_text=True)
    for category in ("pens-pencils", "notebooks", "art-supplies", "accessories"):
        assert f"/products?category={category}" in home
    css = guest.get("/static/css/style.css").get_data(as_text=True)
    assert "../img/products/catalog-atlas.png" in css and "torn-photo" in css

    search = guest.get("/products", query_string={"q": "پاک کن"}).get_data(as_text=True)
    assert "/products/recycled-eraser" in search and "/products/classic-black-pencil" not in search
    pens = guest.get("/products?category=pens-pencils&kind=pen").get_data(as_text=True)
    assert "/products/minimal-pen" in pens and "/products/recycled-pen" in pens
    assert "/products/classic-black-pencil" not in pens
    expensive = guest.get("/products?available=1&price=high").get_data(as_text=True)
    assert "/products/brush-set" in expensive and "/products/classic-black-pencil" not in expensive
    green = guest.get("/products?color=green").get_data(as_text=True)
    assert "/products/rembrandt-colored-pencils" in green and "/products/minimal-pen" not in green
    sorted_low = guest.get("/products?category=pens-pencils&sort=low").get_data(as_text=True)
    assert (sorted_low.index("/products/classic-black-pencil")
            < sorted_low.index("/products/minimal-pen")
            < sorted_low.index("/products/rembrandt-colored-pencils")
            < sorted_low.index("/products/recycled-pen"))
    with app.app_context(), get_db() as db:
        db.execute("UPDATE products SET price = NULL WHERE slug = ?", ("recycled-pen",))
    assert "/products/recycled-pen" not in guest.get("/products?available=1&display=24").get_data(as_text=True)
    for url in ("/about", "/blog", "/guide", "/terms", "/privacy", "/contact"):
        assert guest.get(url).status_code == 200
    assert post(guest, "/contact", name="Buyer", email="buyer@example.com",
                subject="Order question", body="Can I check my order?").location == "/contact"

    staff = staff_client(app)
    assert "Order question" in staff.get("/admin/messages?status=unread").get_data(as_text=True)
    assert "Can I check my order?" in staff.get("/admin/messages/1").get_data(as_text=True)
    post(staff, "/admin/messages/1", read="1")
    assert "Order question" not in staff.get("/admin/messages?status=unread").get_data(as_text=True)


def test_staff_catalog_edit_images_and_archive(tmp_path):
    app = make_app(tmp_path)
    staff = staff_client(app)
    guest = app.test_client()
    for path in ("/admin/categories", "/admin/categories/new", "/admin/products/new",
                 "/admin/reviews", "/admin/messages", "/admin/users/1"):
        assert staff.get(path).status_code == 200
    assert post(staff, "/admin/categories/new", name="Desk", slug="desk", home_slot="2").status_code == 400
    assert post(staff, "/admin/categories/new", name="Desk", slug="desk").status_code == 302
    with app.app_context():
        category_id = get_db().execute("SELECT id FROM categories WHERE slug = 'desk'").fetchone()[0]

    fields = {"name": "New product", "slug": "new-product", "category_id": category_id,
              "price": "۵۰۰۰۰", "kind": "pen", "color": "blue"}
    invalid = post(staff, "/admin/products/new", **fields, images=(BytesIO(b"not an image"), "fake.png"))
    assert invalid.status_code == 400
    assert guest.get("/products/new-product").status_code == 404

    image_data = (ROOT / "static" / "img" / "frames" / "leaf-product.png").read_bytes()
    photos = [(BytesIO(image_data), f"photo-{index}.png") for index in range(2)]
    created = post(staff, "/admin/products/new", **fields, images=photos)
    assert created.status_code == 302 and staff.get(created.location).status_code == 200
    product_id = int(created.location.rsplit("/", 1)[1])
    assert guest.get("/products/new-product?tab=specifications").status_code == 200
    assert guest.get("/media/products/1").mimetype == "image/webp"
    post(staff, f"/admin/products/{product_id}/images/2", action="cover")
    with app.app_context():
        assert get_db().execute("SELECT photo FROM catalog_products WHERE id = ?", (product_id,)).fetchone()[0] == "upload:2"
    assert post(staff, f"/admin/products/{product_id}/images/1", action="remove").status_code == 302
    assert guest.get("/media/products/1").status_code == 404

    post(guest, f"/cart/add/{product_id}")
    post(staff, created.location, is_active="0")
    assert guest.get("/products/new-product").status_code == 404
    assert guest.get("/media/products/2").status_code == 404
    assert staff.get("/media/products/2").status_code == 200
    assert "غیرقابل سفارش" in guest.get("/cart/").get_data(as_text=True)
    post(staff, f"/admin/categories/{category_id}/remove")
    with app.app_context():
        assert get_db().execute("SELECT 1 FROM categories WHERE id = ?", (category_id,)).fetchone()


def test_upgrade_preserves_existing_order_and_price(tmp_path):
    path = tmp_path / "legacy.db"
    db = sqlite3.connect(path)
    try:
        legacy_schema = (ROOT / "schema.sql").read_text(encoding="utf-8").split(
            "CREATE TABLE IF NOT EXISTS checkout_requests", 1
        )[0]
        db.executescript(legacy_schema)
        db.executescript("""
        INSERT INTO categories (id, name, slug) VALUES (10, 'دفتر و نوشت‌افزار', 'stationery');
        INSERT INTO products (id, category_id, name, slug, price, image)
        VALUES (12, 10, 'Old name', 'notebook', 118000, 'img/products/notebook.jpg');
        INSERT INTO users (id, email, password_hash, name, is_admin) VALUES (30, 'shop@example.com', 'old', 'Shop', 1);
        INSERT INTO orders (id, user_id, address, status) VALUES (40, 30, 'Previous address', 'shipped');
        INSERT INTO order_items (order_id, product_id, quantity, unit_price) VALUES (40, 12, 1, 99000);
        """)
    finally:
        db.close()

    for _ in range(2):
        app = create_app({"DATABASE": str(path), "SECRET_KEY": "test", "TESTING": True})
        with app.app_context():
            upgraded = get_db()
            product = upgraded.execute(
                "SELECT is_active, price, photo FROM catalog_products WHERE id = 12"
            ).fetchone()
            assert tuple(product) == (0, 118000, "img/products/notebook.jpg")
            assert upgraded.execute("SELECT is_admin FROM users WHERE id = 30").fetchone()[0] == 1
            assert tuple(upgraded.execute(
                "SELECT unit_price, product_name FROM order_items WHERE order_id = 40"
            ).fetchone()) == (99000, "Old name")
            assert upgraded.execute("SELECT COUNT(*) FROM categories WHERE home_slot IS NOT NULL").fetchone()[0] == 4
            assert upgraded.execute("SELECT COUNT(*) FROM products WHERE is_active = 1").fetchone()[0] == 18
