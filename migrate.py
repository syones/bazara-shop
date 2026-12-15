"""Apply SQLite upgrades without resetting products, users, or orders."""
from seed import complete_starter_catalog, seed

LEGACY_PRODUCTS = (
    "sharpener", "eraser", "pen", "notebook", "fountain-pen",
    "highlighter", "colored-pencils", "paper-bag", "box", "tote",
)
LEGACY_CATEGORIES = ("desk-tools", "packaging", "writing", "stationery")


def migrate(db):
    with db:
        db.execute("BEGIN IMMEDIATE")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version < 1:
            _upgrade_initial_schema(db)
        if version < 2:
            complete_starter_catalog(db)
            db.execute("PRAGMA user_version = 2")
        if version < 3:
            _add_media_visibility(db)
            db.execute("PRAGMA user_version = 3")
        if version < 4:
            _upgrade_bazara_catalog(db)
            db.execute("PRAGMA user_version = 4")
        if version < 5:
            _add_material_dimensions(db)
            db.execute("PRAGMA user_version = 5")


def _columns(db, table):
    return {row[1] for row in db.execute(f"PRAGMA table_info({table})")}


def _add_column(db, table, definition):
    if definition.split()[0] not in _columns(db, table):
        db.execute(f"ALTER TABLE {table} ADD COLUMN {definition}")


def _add_catalog_fields(db):
    _add_column(db, "categories", "home_slot INTEGER CHECK (home_slot BETWEEN 1 AND 4)")
    _add_column(db, "products", "is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1))")
    _add_column(db, "products", "specifications TEXT NOT NULL DEFAULT ''")
    _add_column(db, "products", "faq TEXT NOT NULL DEFAULT ''")
    _add_column(db, "products", "kind TEXT NOT NULL DEFAULT ''")
    _add_column(db, "products", "color TEXT NOT NULL DEFAULT ''")
    _add_column(db, "products", "material TEXT NOT NULL DEFAULT ''")
    _add_column(db, "products", "dimensions TEXT NOT NULL DEFAULT ''")
    _add_column(db, "users", "auth_version INTEGER NOT NULL DEFAULT 0")
    _add_column(db, "orders", "recipient TEXT NOT NULL DEFAULT ''")
    _add_column(db, "orders", "phone TEXT NOT NULL DEFAULT ''")
    _add_column(db, "orders", "tracking_code TEXT NOT NULL DEFAULT ''")
    _add_column(db, "order_items", "product_name TEXT NOT NULL DEFAULT ''")


def _rebuild_catalog_view(db):
    db.execute("DROP VIEW IF EXISTS catalog_products")
    db.execute(
        """CREATE VIEW catalog_products AS
           SELECT p.*, c.name AS category_name, c.slug AS category_slug,
                  COALESCE((SELECT 'upload:' || m.id FROM product_media m
                            WHERE m.product_id = p.id AND m.is_visible = 1
                            ORDER BY m.is_cover DESC, m.id LIMIT 1), p.image) AS photo
           FROM products p JOIN categories c ON c.id = p.category_id"""
    )


def _upgrade_initial_schema(db):
    _add_catalog_fields(db)
    for statement in (
        "CREATE UNIQUE INDEX categories_home_slot ON categories(home_slot)",
        "CREATE INDEX orders_customer ON orders(user_id, id)",
        "CREATE INDEX order_items_product ON order_items(product_id)",
    ):
        if "already exists" not in statement:
            try:
                db.execute(statement)
            except Exception as error:  # existing index on an older database
                if "already exists" not in str(error):
                    raise
    seed(db)
    db.execute(
        "UPDATE order_items SET product_name = (SELECT name FROM products WHERE id = product_id)"
    )
    db.execute("PRAGMA user_version = 1")


def _add_media_visibility(db):
    _add_column(
        db, "product_media",
        "is_visible INTEGER NOT NULL DEFAULT 1 CHECK (is_visible IN (0,1))",
    )
    _rebuild_catalog_view(db)


def _add_material_dimensions(db):
    _add_column(db, "products", "material TEXT NOT NULL DEFAULT ''")
    _add_column(db, "products", "dimensions TEXT NOT NULL DEFAULT ''")


def _upgrade_bazara_catalog(db):
    """Archive the old starter catalog, keep order history, and add the recycled shop."""
    _add_catalog_fields(db)
    product_marks = ", ".join("?" for _ in LEGACY_PRODUCTS)
    category_marks = ", ".join("?" for _ in LEGACY_CATEGORIES)
    db.execute(
        f"UPDATE products SET is_active = 0 WHERE slug IN ({product_marks})", LEGACY_PRODUCTS
    )
    db.execute(
        f"UPDATE categories SET home_slot = NULL WHERE slug IN ({category_marks})", LEGACY_CATEGORIES
    )
    seed(db)
    _rebuild_catalog_view(db)
