from io import BytesIO

from flask import Blueprint, abort, g, request, send_file
from PIL import Image, ImageOps

from db import get_db

bp = Blueprint("media", __name__, url_prefix="/media")
MAX_IMAGES = 6
MAX_IMAGE_BYTES = 3 * 1024 * 1024
ATLAS = {
    "notebook": (0, 0), "pen": (1, 0), "eraser": (2, 0), "sharpener": (3, 0),
    "fountain-pen": (0, 1), "highlighter": (1, 1), "colored-pencils": (2, 1), "paper-bag": (3, 1),
    "box": (0, 2), "tote": (1, 2),
    "notebook-angle": (2, 2), "notebook-open": (3, 2),
}
EXTRA_PHOTOS = {
    "img/products/classic-black-pencil.jpg": [
        "img/products/classic-black-pencil-2.jpg",
        "img/products/classic-black-pencil-3.jpg",
        "img/products/classic-black-pencil-4.jpg",
        "img/products/classic-black-pencil-5.jpg",
    ],
}


def references(db, product):
    uploads = db.execute(
        "SELECT id FROM product_media WHERE product_id = ? AND is_visible = 1 ORDER BY is_cover DESC, id",
        (product["id"],),
    ).fetchall()
    if uploads:
        return [f"upload:{row['id']}" for row in uploads]
    image = product["image"]
    if image in EXTRA_PHOTOS:
        return [image, *EXTRA_PHOTOS[image]]
    if image == "atlas:notebook":
        return [image, "atlas:notebook-angle"]
    return [image] if image else []


def read_uploads():
    uploads = [file for file in request.files.getlist("images") if file.filename]
    if len(uploads) > MAX_IMAGES:
        raise ValueError("برای هر محصول حداکثر ۶ تصویر انتخاب کنید.")
    pictures = []
    for file in uploads:
        raw = file.stream.read(MAX_IMAGE_BYTES + 1)
        if len(raw) > MAX_IMAGE_BYTES:
            raise ValueError("حجم هر تصویر باید حداکثر ۳ مگابایت باشد.")
        try:
            with Image.open(BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as source:
                if source.width * source.height > 16_000_000 or getattr(source, "is_animated", False):
                    raise ValueError("تصویر باید ثابت و کوچک‌تر از ۱۶ مگاپیکسل باشد.")
                picture = ImageOps.exif_transpose(source).convert("RGBA")
                picture.thumbnail((1100, 1100), Image.Resampling.LANCZOS)
                output = BytesIO()
                picture.save(output, "WEBP", quality=86)
                pictures.append(output.getvalue())
        except (OSError, Image.DecompressionBombError) as error:
            raise ValueError("تصویر معتبر JPG، PNG یا WebP انتخاب کنید.") from error
    return pictures


@bp.get("/products/<int:image_id>")
def image(image_id):
    row = get_db().execute(
        """SELECT m.image_data, m.is_visible, p.is_active
           FROM product_media m JOIN products p ON p.id = m.product_id
           WHERE m.id = ? AND ((p.is_active = 1 AND m.is_visible = 1) OR ?)""",
        (image_id, bool(g.user and g.user["is_admin"])),
    ).fetchone()
    if row is None:
        abort(404)
    response = send_file(BytesIO(row["image_data"]), mimetype="image/webp")
    if not row["is_active"] or not row["is_visible"]:
        response.headers["Cache-Control"] = "private, no-store"
    return response
