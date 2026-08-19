"""Admin blueprint: user management."""
from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from .auth import admin_required
from .models import (
    create_user, delete_user_sessions, get_active_session, get_user_by_id,
    get_user_by_username, list_users, toggle_user_active,
)

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.route("/users")
@admin_required
def users():
    all_users = list_users(g.db)
    # Attach session info to each user
    user_data = []
    for u in all_users:
        session = get_active_session(g.db, u["user_id"])
        user_data.append({
            "user": u,
            "session": session,
        })
    return render_template("admin_users.html", user_data=user_data)


@admin_bp.route("/users/create", methods=["POST"])
@admin_required
def create_user_route():
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    display_name = request.form.get("display_name", "").strip() or None
    role = request.form.get("role", "viewer")

    if not username or not password:
        flash("Username and password are required.", "error")
        return redirect(url_for("admin.users"))

    if len(password) < 8:
        flash("Password must be at least 8 characters.", "error")
        return redirect(url_for("admin.users"))

    if role not in ("admin", "viewer"):
        role = "viewer"

    existing = get_user_by_username(g.db, username)
    if existing:
        flash(f"Username '{username}' already exists.", "error")
        return redirect(url_for("admin.users"))

    create_user(g.db, username, password, display_name, role)
    flash(f"User '{username}' created.", "success")
    return redirect(url_for("admin.users"))


@admin_bp.route("/users/<user_id>/toggle", methods=["POST"])
@admin_required
def toggle_user(user_id):
    user = get_user_by_id(g.db, user_id)
    if not user:
        flash("User not found.", "error")
        return redirect(url_for("admin.users"))

    # Prevent admin from disabling themselves
    if user_id == g.user["user_id"]:
        flash("You cannot disable your own account.", "error")
        return redirect(url_for("admin.users"))

    toggle_user_active(g.db, user_id)
    user = get_user_by_id(g.db, user_id)
    status = "enabled" if user["is_active"] else "disabled"
    flash(f"User '{user['username']}' has been {status}.", "success")
    return redirect(url_for("admin.users"))


@admin_bp.route("/users/<user_id>/force-logout", methods=["POST"])
@admin_required
def force_logout(user_id):
    user = get_user_by_id(g.db, user_id)
    if not user:
        flash("User not found.", "error")
        return redirect(url_for("admin.users"))

    delete_user_sessions(g.db, user_id)
    flash(f"User '{user['username']}' has been logged out.", "success")
    return redirect(url_for("admin.users"))
