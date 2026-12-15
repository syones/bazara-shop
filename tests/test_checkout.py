from app import create_app
from auth import add_user
from db import get_db
from test_accounts import post


def test_checkout_and_fulfillment(tmp_path):
    app = create_app({"DATABASE": str(tmp_path / "shop.db"), "SECRET_KEY": "test"})
    customer, other, staff = [app.test_client() for _ in range(3)]
    with app.app_context():
        add_user("staff@example.com", "password", "Staff", is_admin=1)
        pencil, unpriced = [get_db().execute(
            "SELECT id FROM products WHERE slug = ?", (slug,)
        ).fetchone()["id"] for slug in ("classic-black-pencil", "recycled-pen")]
        with get_db() as db:
            db.execute("UPDATE products SET price = NULL WHERE id = ?", (unpriced,))
    assert customer.get("/").status_code == 200
    assert customer.get("/products").status_code == 200
    assert customer.get("/products/classic-black-pencil").status_code == 200
    assert customer.post(f"/cart/add/{pencil}").status_code == 400
    post(customer, f"/cart/add/{unpriced}")
    with customer.session_transaction() as state:
        assert not state.get("cart")
    post(customer, f"/cart/add/{pencil}")
    post(customer, f"/cart/update/{pencil}", quantity=2)
    login = customer.get("/cart/checkout")
    assert login.location.endswith("/login?checkout=1")
    registration = post(customer, "/register?checkout=1", name="Buyer",
                        email="buyer@example.com", password="password")
    assert registration.location.endswith("/cart/checkout")
    assert customer.get(registration.location).status_code == 200
    with customer.session_transaction() as state:
        key = state["checkout"]["key"]

    post(staff, "/login", email="staff@example.com", password="password")
    assert post(staff, f"/admin/products/{pencil}", price="120000").status_code == 302
    assert post(customer, "/cart/checkout", checkout_key=key, address="Address").location == "/cart/"
    customer.get("/cart/checkout")
    with customer.session_transaction() as state:
        key = state["checkout"]["key"]
    assert post(customer, "/cart/checkout", checkout_key=key, address=" ").status_code == 400

    order = post(customer, "/cart/checkout", checkout_key=key, address="Address")
    assert order.location == "/cart/success/1"
    assert post(customer, "/cart/checkout", checkout_key=key, address="Address").location == order.location
    order_page = customer.get("/account/orders/1")
    assert order_page.status_code == 200
    for heading in ("تعداد", "قیمت واحد", "مبلغ"):
        assert f'data-label="{heading}"' in order_page.get_data(as_text=True)
    with customer.session_transaction() as state:
        assert not state.get("cart")

    post(other, "/register", name="Other", email="other@example.com", password="password")
    assert other.get(order.location).status_code == 404
    assert post(other, "/admin/orders/1", status="shipped", previous="pending").status_code == 403
    assert staff.get("/admin/orders/1").status_code == 200
    assert post(staff, "/admin/orders/1", status="shipped", previous="pending").status_code == 302
    assert post(staff, "/admin/orders/1", status="cancelled", previous="pending").status_code == 409
    post(staff, f"/admin/products/{pencil}", price="")
    with app.app_context():
        db = get_db()
        assert db.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 1
        assert tuple(db.execute("SELECT status, address FROM orders").fetchone()) == ("shipped", "Address")
        assert tuple(db.execute("SELECT quantity, unit_price FROM order_items").fetchone()) == (2, 120000)
