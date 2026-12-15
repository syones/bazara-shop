from flask import abort

STATUS_LABELS = {
    "pending": "در انتظار پیگیری",
    "paid": "پرداخت آفلاین تأیید شد",
    "shipped": "ارسال شد",
    "cancelled": "لغو شد",
}

STATUS_TRANSITIONS = {
    "pending": ("paid", "shipped", "cancelled"),
    "paid": ("shipped", "cancelled"),
    "shipped": (),
    "cancelled": (),
}

ORDER_LIST = """SELECT o.id, o.user_id, o.status, o.created_at, u.name, u.email,
                       COALESCE((SELECT SUM(i.quantity * i.unit_price) FROM order_items i WHERE i.order_id = o.id), 0)
                       AS total
                FROM orders o JOIN users u ON u.id = o.user_id"""


def order_detail(db, order_id, user_id=None):
    order = db.execute(
        """SELECT o.*, coalesce(nullif(o.recipient, ''), u.name) AS name, u.email,
                  u.phone AS account_phone
           FROM orders o JOIN users u ON u.id = o.user_id
           WHERE o.id = ? AND (? IS NULL OR o.user_id = ?)""",
        (order_id, user_id, user_id),
    ).fetchone()
    if order is None:
        abort(404)
    items = db.execute(
        """SELECT coalesce(nullif(i.product_name, ''), p.name) AS name, p.slug, p.is_active,
                  i.quantity, i.unit_price, i.quantity * i.unit_price AS subtotal
           FROM order_items i JOIN products p ON p.id = i.product_id
           WHERE i.order_id = ? ORDER BY p.id""",
        (order_id,),
    ).fetchall()
    return order, items, sum(item["subtotal"] for item in items)


def timeline(db, order_id):
    return db.execute(
        "SELECT status, created_at FROM order_events WHERE order_id = ? ORDER BY id", (order_id,)
    ).fetchall()


def change_status(db, order_id, previous, status, tracking=""):
    with db:
        updated = db.execute(
            "UPDATE orders SET status = ?, tracking_code = ? WHERE id = ? AND status = ?",
            (status, tracking, order_id, previous),
        )
        if not updated.rowcount:
            abort(409)
        db.execute("INSERT INTO order_events (order_id, status) VALUES (?, ?)", (order_id, status))
