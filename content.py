from flask import flash, g, redirect, render_template, request, url_for

from db import get_db
from validation import valid_email

PAGES = {
    "about": "درباره ما",
    "blog": "وبلاگ",
    "contact": "تماس با ما",
    "guide": "راهنمای خرید",
    "terms": "شرایط سفارش",
    "privacy": "حریم خصوصی",
}


def page(name):
    fields, error = {}, None
    if name == "contact":
        if g.user:
            fields.update(name=g.user["name"], email=g.user["email"])
        if request.method == "POST":
            fields = {key: request.form.get(key, "").strip() for key in ("name", "email", "subject", "body")}
            if (not 1 <= len(fields["name"]) <= 80 or not valid_email(fields["email"])
                    or not 1 <= len(fields["subject"]) <= 120 or not 1 <= len(fields["body"]) <= 2000):
                error = "نام، ایمیل معتبر، موضوع و متن پیام را در محدودهٔ مشخص‌شده وارد کنید."
            else:
                with get_db() as db:
                    db.execute(
                        "INSERT INTO messages (name, email, subject, body) VALUES (:name, :email, :subject, :body)",
                        fields,
                    )
                flash("پیام شما ثبت شد.")
                return redirect(url_for("page", name="contact"))
    return render_template("page.html", name=name, title=PAGES[name], fields=fields, error=error)
