# بازآرا | Bazara

A Persian, right-to-left online shop for recycled stationery, built with Flask
and SQLite. The storefront follows the supplied mockups: cream paper theme,
corrugated edges, torn-paper product cards, pill navigation, category filters
and product pages. Every shop panel works: storefront, cart, checkout, customer
account, login and staff administration.

## Run locally

From this directory:

```bash
python -m pip install -r requirements.txt
python app.py
```

Open <http://127.0.0.1:5051/>. On Windows, double-click `Bazara.bat` on the
desktop to start the server and open the shop in the browser.

The app creates or upgrades `shop.db` without replacing existing orders,
accounts, or prices. Set `BAMDAD_DATABASE` to use a separate SQLite path.

## Catalog

Four categories sit on the home page, right to left:

| Slot | Category | Products |
| --- | --- | --- |
| 1 | خودکار و مداد | مداد مشکی کلاسیک، مداد رنگی رامبرانتی، خودکار مینیمال، خودکار بازیافتی |
| 2 | دفتر | دفتر یادداشت کرافت، دفترچه بازیافتی سیمی، دفتر برنامه‌ریزی روزانه، دفتر طراحی |
| 3 | لوازم طراحی | قلم‌مو طراحی، مداد رنگی چوبی، ماژیک طراحی، خودنویس هنری |
| 4 | اکسسوری | گیره و چسب کاغذی بازیافتی، پاک‌کن بازیافتی، تراش چوبی، کیسه کاغذی، جعبه بسته‌بندی، ساک دستی |

Prices are editable starting values in whole toman. Prices shown in the
supplied mockups are used as-is (25,000 / 45,000 / 29,000 / 50,000). Remaining
prices follow the starter catalog benchmarks from the previous shop; confirm
details before taking real orders. Staff can edit or clear a price to pause
orders for that product.

Catalog database version 4 archives the old starter products (their history
and order records stay intact) and adds the recycled-stationery catalog plus
`kind` (product type) and `color` fields used by the category filters.

## Storefront features

- Category page filters: product type, price range and color, plus sorting
  (newest, lowest price, highest price) and page size (12 or 24).
- Product page: gallery with thumbnails, rating from published reviews,
  description, specifications, FAQ, quantity selector and add-to-cart.
- Search, cart, and checkout without an online payment gateway.
- Customer account: orders, cancellation of pending orders, delivery details,
  password change, and verified reviews for shipped orders.
- Reviews appear after staff approval.

## Administration

Create an admin account locally:

```bash
flask --app app create-admin
```

Sign in and open <http://127.0.0.1:5051/admin/>. Staff can manage products
(including type and color), gallery images, categories and home slots, orders
and offline fulfillment, reviews, customers and contact messages. Products are
archived, not deleted, so old orders keep their items.

Run tests with `python -m pytest`.

## Artwork

Product and category images were cropped from the supplied mockups into
`static/img/products/`; the original frame artwork files in
`static/img/frames/` are unchanged. The illustrative product atlas
(`static/img/products/catalog-atlas.png`) supplies the remaining products.
[Vazirmatn](https://github.com/rastikerdar/vazirmatn) is served locally with its
[font license](static/fonts/OFL.txt).
