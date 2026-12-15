import sqlite3
from math import ceil
from pathlib import Path
from typing import NamedTuple

from flask import current_app, g

BASE = Path(__file__).parent


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


class ResultPage(NamedTuple):
    rows: list
    page: int
    pages: int
    total: int


def paginate(db, sql, args, order_by, page, per_page=20):
    total = db.execute(f"SELECT COUNT(*) FROM ({sql})", args).fetchone()[0]
    pages = max(1, ceil(total / per_page))
    page = min(max(1, page), pages)
    rows = db.execute(
        f"{sql} ORDER BY {order_by} LIMIT ? OFFSET ?", (*args, per_page, (page - 1) * per_page)
    ).fetchall()
    return ResultPage(rows, page, pages, total)


def search_pattern(value):
    return "%" + value.replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"


def init_db():
    from migrate import migrate

    db = get_db()
    db.executescript((BASE / "schema.sql").read_text(encoding="utf-8"))
    migrate(db)
