"""Sessions, CSRF protection and access guards."""
import os
import secrets
from functools import wraps
from pathlib import Path
from flask import abort, g, redirect, request, session, url_for
from db import get_db

def secret_key(root):
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    path = Path(root) / ".secret_key"
    if not path.exists():
        path.write_text(secrets.token_hex(32))
    return path.read_text()

def csrf_token():
    return session.setdefault("csrf", secrets.token_hex(16))

def init_security(app):
    if not app.config["SECRET_KEY"]:
        app.config["SECRET_KEY"] = secret_key(app.root_path)
    app.config.update(SESSION_COOKIE_SAMESITE="Lax")
    app.jinja_env.globals["csrf_token"] = csrf_token

    @app.before_request
    def protect_and_load_user():
        if request.method == "POST":
            sent = request.form.get("csrf", "")
            if not secrets.compare_digest(sent.encode(), session.get("csrf", "").encode()) or not sent:
                abort(400)
        uid = session.get("user_id")
        g.user = get_db().execute(
            "SELECT * FROM users WHERE id = ? AND auth_version = ?",
            (uid, session.get("auth_version", 0)),
        ).fetchone() if uid else None
        if uid and g.user is None:
            session.clear()

def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            return redirect(url_for("auth.login", checkout=1) if request.endpoint == "cart.checkout"
                            else url_for("auth.login"))
        return view(*args, **kwargs)
    return wrapped

def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if not g.user["is_admin"]:
            abort(403)
        return view(*args, **kwargs)
    return wrapped
