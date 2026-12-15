import sqlite3
from time import time

import click
from flask import Blueprint, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from db import get_db
from validation import valid_email, valid_password

bp = Blueprint("auth", __name__, cli_group=None)
LOCK_SECONDS = 15 * 60
MAX_FAILURES = 5


def add_user(email, password, name, is_admin=0):
    with get_db() as db:
        cursor = db.execute(
            "INSERT INTO users (email, password_hash, name, is_admin) VALUES (?, ?, ?, ?)",
            (email.strip().lower(), generate_password_hash(password), name.strip(), is_admin),
        )
    return cursor.lastrowid


def sign_in(user_id, auth_version=0):
    cart = session.get("cart")
    previous_user = session.get("user_id")
    session.clear()
    session.update(user_id=user_id, auth_version=auth_version)
    if cart and previous_user in (None, user_id):
        session["cart"] = cart


def signed_in_destination(is_admin=False):
    if request.args.get("checkout") == "1":
        return url_for("cart.checkout")
    return url_for("admin.dashboard" if is_admin else "account.dashboard")


@bp.route("/register", methods=["GET", "POST"])
def register():
    error, email, name = None, "", ""
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        name = request.form.get("name", "").strip()
        password = request.form.get("password", "")
        if not valid_email(email) or not 1 <= len(name) <= 80 or not valid_password(password):
            error = "نام، ایمیل معتبر و رمز عبور ۸ تا ۱۲۸ نویسه‌ای لازم است."
        else:
            try:
                sign_in(add_user(email, password, name))
            except sqlite3.IntegrityError:
                error = "با این ایمیل قبلاً ثبت‌نام شده است."
            else:
                return redirect(signed_in_destination())
    return render_template("auth.html", register=True, error=error, email=email, name=name)


@bp.route("/login", methods=["GET", "POST"])
def login():
    error, email, status = None, "", 200
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()[:254]
        ip = request.remote_addr or ""
        now = int(time())
        db = get_db()
        entry = db.execute(
            "SELECT failures FROM login_attempts WHERE email = ? AND ip = ? AND expires_at > ?",
            (email, ip, now),
        ).fetchone()
        if entry and entry["failures"] >= MAX_FAILURES:
            error, status = "تعداد تلاش‌ها زیاد است. ۱۵ دقیقه دیگر دوباره امتحان کنید.", 429
        else:
            user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
            password = request.form.get("password", "")
            if user and check_password_hash(user["password_hash"], password):
                with db:
                    db.execute("DELETE FROM login_attempts WHERE email = ? AND ip = ?", (email, ip))
                sign_in(user["id"], user["auth_version"])
                return redirect(signed_in_destination(user["is_admin"]))
            with db:
                db.execute("DELETE FROM login_attempts WHERE expires_at <= ?", (now,))
                db.execute(
                    """INSERT INTO login_attempts (email, ip, failures, expires_at) VALUES (?, ?, 1, ?)
                       ON CONFLICT(email, ip) DO UPDATE SET failures = failures + 1""",
                    (email, ip, now + LOCK_SECONDS),
                )
            error = "ایمیل یا رمز عبور درست نیست."
    return render_template("auth.html", register=False, error=error, email=email), status


@bp.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


@bp.cli.command("create-admin")
@click.option("--email", prompt=True)
@click.option("--name", prompt=True)
@click.password_option()
def create_admin(email, name, password):
    if not valid_email(email.strip()) or not 1 <= len(name.strip()) <= 80 or not valid_password(password):
        raise click.ClickException("Enter a valid email, a name, and a password of 8–128 characters.")
    try:
        add_user(email, password, name, is_admin=1)
    except sqlite3.IntegrityError as exc:
        raise click.ClickException("That email is already registered.") from exc
    click.echo("Admin created.")
