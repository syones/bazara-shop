from db import get_db
from test_accounts import post
from test_storefront import make_app, staff_client


def test_profile_password_and_login_limit(tmp_path):
    app = make_app(tmp_path)
    client, second = app.test_client(), app.test_client()
    post(client, "/register", name="Buyer", email="buyer@example.com", password="oldpassword")
    post(second, "/login", email="buyer@example.com", password="oldpassword")
    assert second.get("/account/").status_code == 200
    post(client, "/account/profile", name="Buyer", phone="1234", address="Saved address")
    assert b"Saved address" in client.get("/account/profile").data
    assert post(client, "/account/password", current="oldpassword",
                password="newpassword", confirm="newpassword").status_code == 302
    assert client.get("/account/password").status_code == 200
    assert second.get("/account/").location.endswith("/login")
    assert post(second, "/login", email="buyer@example.com", password="newpassword").status_code == 302

    for _ in range(5):
        assert post(second, "/login", email="buyer@example.com", password="wrong").status_code == 200
    assert post(second, "/login", email="buyer@example.com", password="newpassword").status_code == 429


def test_order_cancellation_and_verified_reviews(tmp_path):
    app = make_app(tmp_path)
    customer = app.test_client()
    staff = staff_client(app)
    post(customer, "/register", name="Buyer", email="buyer@example.com", password="password")
    with app.app_context():
        pencil = get_db().execute("SELECT id FROM products WHERE slug = 'classic-black-pencil'").fetchone()[0]

    def place_order():
        post(customer, f"/cart/add/{pencil}")
        customer.get("/cart/checkout")
        with customer.session_transaction() as state:
            key = state["checkout"]["key"]
        return post(customer, "/cart/checkout", checkout_key=key, address="Buyer address").location

    success_url = place_order()
    assert customer.get(success_url).status_code == 200
    order_url = success_url.replace("/cart/success/", "/account/orders/")
    assert customer.get(order_url).status_code == 200
    assert post(customer, order_url, action="cancel").status_code == 302
    assert post(customer, order_url, action="cancel").status_code == 409
    assert post(customer, "/products/classic-black-pencil", rating=5, body="Great product").status_code == 403
    success_url = place_order()
    order_id = success_url.rsplit("/", 1)[1]
    order_url = f"/account/orders/{order_id}"
    assert post(staff, f"/admin/orders/{order_id}", previous="pending", status="shipped",
                tracking="ABC123").status_code == 302
    assert b"ABC123" in customer.get(order_url).data
    assert post(customer, order_url, action="cancel").status_code == 409

    review_page = "/products/classic-black-pencil?tab=reviews"
    assert post(customer, "/products/classic-black-pencil", rating=5, body="Great product").status_code == 302
    visitor = app.test_client()
    assert b"Great product" not in visitor.get(review_page).data
    assert post(staff, "/admin/reviews/1", state="published", version=0).status_code == 302
    assert b"Great product" in visitor.get(review_page).data

    post(customer, "/products/classic-black-pencil", rating=4, body="Edited review")
