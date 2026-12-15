from app import create_app


def test_pages(tmp_path):
    client = create_app({"DATABASE": str(tmp_path / "t.db")}).test_client()
    for url in ["/", "/products", "/products?category=pens-pencils", "/products/classic-black-pencil", "/about"]:
        assert client.get(url).status_code == 200, url
    assert client.get("/products/missing").status_code == 404
