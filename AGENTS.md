# Bamdad (با مداد): Persian online shop for recycled stationery

## Stack
Python 3.10+, Flask, sqlite3 (standard library, no ORM), Jinja templates, plain CSS. No JS framework.

## Commands
- Run: `python app.py` (creates and seeds shop.db)
- Test: `python -m pytest`

## Layout
app.py (application factory), catalog.py (storefront), auth.py, account.py, admin.py and cart.py (blueprints), security.py (CSRF, guards), db.py (connection), migrate.py (SQLite upgrades), schema.sql, seed.py, templates/, static/
static/img/mockups/ holds the target design. Match it.

## Rules
- UI text is Persian, layout is RTL. Code and comments are English.
- SQL values go through `?` parameters, never string formatting.
- Prices are integer toman; NULL means not priced. Never invent prices or product facts.
- Every POST form needs CSRF protection.
- schema.sql only creates missing tables. For column changes, add a migration step.
- SEO is out of scope.
- Do one task at a time, add tests for it, and run the tests before finishing.

## Storefront and fulfillment
The supplied leaf frames are in `static/img/frames/leaf-wave.png` and
`static/img/frames/leaf-product.png`; keep their original artwork when
changing product photography or page layout.

Checkout records orders without a payment gateway. Archive products rather
than deleting them so order history remains intact. Create an admin with
`flask --app app create-admin`. Only show social or external contact links
when the owner supplies the corresponding destinations.
