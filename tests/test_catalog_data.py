import sqlite3
from io import BytesIO

from db import BASE, get_db
from migrate import _upgrade_initial_schema
from test_accounts import post
from test_storefront import make_app, staff_client


def test_starter_catalog_is_complete_and_purchasable(tmp_path):
    app = make_app(tmp_path)
    client = app.test_client()
    with app.app_context():
        products = get_db().execute("SELECT * FROM catalog_products").fetchall()
    assert len(products) == 18
    listing = client.get("/products?available=1&display=24").get_data(as_text=True)
    for product in products:
        url = f"/products/{product['slug']}"
        assert f'href="{url}"' in listing
        assert product["price"] > 0 and product["photo"]
        for field in ("tagline", "description", "specifications", "faq"):
            assert product[field].strip()
        page = client.get(url).get_data(as_text=True)
        assert product["tagline"] in page and product["description"] in page
        assert app.jinja_env.filters["toman"](product["price"]) in page
        specs = client.get(url + "?tab=specifications").get_data(as_text=True)
        for line in product["specifications"].splitlines():
            label, value = line.split(": ", 1)
            assert f"<dt>{label}</dt><dd>{value}</dd>" in specs
        faq = client.get(url + "?tab=faq").get_data(as_text=True)
        question, answer = product["faq"].splitlines()
        assert question in faq and answer in faq
        assert post(client, f"/cart/add/{product['id']}").location == "/cart/"
    total = sum(product["price"] for product in products)
    assert app.jinja_env.filters["toman"](total) in client.get("/cart/").get_data(as_text=True)


def test_v1_fills_only_missing_starter_fields_once(tmp_path):
    db = sqlite3.connect(tmp_path / "store.db")
    with db:
        db.executescript((BASE / "schema.sql").read_text(encoding="utf-8"))
        _upgrade_initial_schema(db)
        db.execute("UPDATE products SET price = ?, tagline = ? WHERE slug = ?", (123456, "Custom", "recycled-tote"))
        db.execute("UPDATE products SET name = ? WHERE slug = ?", ("دفتر قدیمی", "kraft-notebook"))
        db.execute("UPDATE products SET is_active = 0, price = NULL WHERE slug = ?", ("packaging-box",))
        db.execute("UPDATE products SET name = ?, price = NULL WHERE slug = ?", ("Custom", "recycled-eraser"))
        db.execute("UPDATE products SET price = NULL, tagline = '', faq = '' WHERE slug = ?", ("wooden-sharpener",))
        db.execute("INSERT INTO product_media (product_id, image_data) SELECT id, ? FROM products WHERE slug = ?",
                   (b"example", "recycled-tote"))
    db.close()

    with make_app(tmp_path).app_context(), get_db() as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 4
        rows = {row["slug"]: row for row in db.execute("SELECT * FROM catalog_products")}
        assert rows["wooden-sharpener"]["price"] == 24000 and rows["wooden-sharpener"]["faq"]
        assert rows["recycled-tote"]["price"] == 123456 and rows["recycled-tote"]["tagline"] == "Custom"
        assert rows["recycled-tote"]["photo"] == "upload:1"
        assert rows["kraft-notebook"]["name"] == "دفتر قدیمی"
        for slug in ("packaging-box", "recycled-eraser"):
            assert rows[slug]["price"] is None
        assert rows["recycled-eraser"]["name"] == "Custom"
        db.execute("UPDATE products SET price = NULL, faq = '' WHERE slug = ?", ("classic-black-pencil",))

    with make_app(tmp_path).app_context():
        row = get_db().execute("SELECT price, faq FROM products WHERE slug = ?", ("classic-black-pencil",)).fetchone()
        assert tuple(row) == (None, "")


def test_hidden_upload_is_private_and_original_art_returns(tmp_path):
    app = make_app(tmp_path)
    guest = app.test_client()
    staff = staff_client(app)
    customer = app.test_client()
    post(customer, "/register", name="Buyer", email="buyer@example.com", password="buyer1234")
    with app.app_context():
        product_id = get_db().execute("SELECT id FROM products WHERE slug = ?", ("recycled-tote",)).fetchone()[0]
    edit = f"/admin/products/{product_id}"
    action = edit + "/images/1"
    photo = "/media/products/1"
    data = (BASE / "static/img/logo.png").read_bytes()
    assert post(staff, edit, images=(BytesIO(data), "test.png")).status_code == 302
    assert photo in guest.get("/products/recycled-tote").get_data(as_text=True)
    original = guest.get(photo).data
    assert post(customer, action, action="hide").status_code == 403
    assert post(staff, action, action="hide").status_code == 302
    for visitor in (guest, customer):
        assert visitor.get(photo).status_code == 404
        for path in ("/products", "/products/recycled-tote"):
            assert photo not in visitor.get(path).get_data(as_text=True)
    with app.app_context():
        assert get_db().execute("SELECT photo FROM catalog_products WHERE id = ?", (product_id,)).fetchone()[0] == "atlas:tote"
    private = staff.get(photo)
    assert private.data == original and private.headers["Cache-Control"] == "private, no-store"
    assert 'value="show"' in staff.get(edit).get_data(as_text=True)
    assert post(staff, action, action="cover").status_code == 400
    assert post(staff, action, action="show").status_code == 302
    assert guest.get(photo).data == original
    assert photo in guest.get("/products/recycled-tote").get_data(as_text=True)
