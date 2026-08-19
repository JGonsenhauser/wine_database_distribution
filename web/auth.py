"""Authentication blueprint: login, logout, decorators."""
from functools import wraps

from flask import (
    Blueprint, flash, g, redirect, render_template, request, url_for,
)

from .models import (
    create_session, get_user_by_session, get_user_by_username, verify_password,
)

auth_bp = Blueprint("auth", __name__)


# ── Decorators ────────────────────────────────────────────────

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = request.cookies.get("session_token")
        if not token:
            return redirect(url_for("auth.login"))
        user = get_user_by_session(g.db, token)
        if not user:
            resp = redirect(url_for("auth.login"))
            resp.delete_cookie("session_token")
            flash("Session expired. Please log in again.", "warning")
            return resp
        g.user = user
        return f(*args, **kwargs)
    return decorated


def admin_required(f):
    @wraps(f)
    @login_required
    def decorated(*args, **kwargs):
        if g.user["role"] != "admin":
            flash("Admin access required.", "error")
            return redirect(url_for("views.dashboard"))
        return f(*args, **kwargs)
    return decorated


# ── Routes ────────────────────────────────────────────────────

@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html")

    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")

    if not username or not password:
        flash("Username and password are required.", "error")
        return render_template("login.html"), 400

    user = get_user_by_username(g.db, username)

    if not user or not verify_password(user, password):
        flash("Invalid username or password.", "error")
        return render_template("login.html"), 401

    if not user["is_active"]:
        flash("Your account has been disabled. Contact an administrator.", "error")
        return render_template("login.html"), 403

    # Single-session enforcement: deletes any prior sessions for this user
    token = create_session(
        g.db,
        user["user_id"],
        ip_address=request.remote_addr,
        user_agent=request.headers.get("User-Agent", "")[:200],
    )

    resp = redirect(url_for("views.dashboard"))
    resp.set_cookie(
        "session_token",
        token,
        max_age=86400,
        httponly=True,
        samesite="Lax",
    )
    return resp


@auth_bp.route("/logout")
def logout():
    token = request.cookies.get("session_token")
    if token:
        user = get_user_by_session(g.db, token)
        if user:
            from .models import delete_user_sessions
            delete_user_sessions(g.db, user["user_id"])
    resp = redirect(url_for("auth.login"))
    resp.delete_cookie("session_token")
    flash("You have been logged out.", "info")
    return resp
