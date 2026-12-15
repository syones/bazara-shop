from app import create_app
from auth import add_user

def post(client, url, **data):
    client.get("/login")
    with client.session_transaction() as s:
        data["csrf"] = s["csrf"]
    return client.post(url, data=data)

def test_access_control(tmp_path):
    app = create_app({"DATABASE": str(tmp_path / "t.db"), "SECRET_KEY": "test"})
    client = app.test_client()
    assert client.get("/account/").status_code == 302
    assert client.get("/admin/").status_code == 302
    assert client.post("/login", data={}).status_code == 400
    post(client, "/register", name="a", email="a@b.co", password="12345678")
    assert client.get("/account/").status_code == 200
    assert client.get("/admin/users").status_code == 403
    with app.app_context():
        add_user("admin@b.co", "12345678", "admin", is_admin=1)
    post(client, "/login", email="admin@b.co", password="12345678")
    for url in ["/admin/", "/admin/products", "/admin/orders", "/admin/users"]:
        assert client.get(url).status_code == 200, url
