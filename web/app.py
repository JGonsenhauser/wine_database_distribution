"""Flask application factory for WineRoutes dashboard."""
import os

from flask import Flask, g

from .models import cleanup_expired_sessions, get_db


def create_app():
    app = Flask(__name__)
    app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-change-in-production")
    app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024  # 20 MB uploads

    db_path = os.environ.get("DB_PATH")

    @app.before_request
    def open_db():
        g.db = get_db(db_path)

    @app.teardown_appcontext
    def close_db(exc):
        db = g.pop("db", None)
        if db:
            db.close()

    # Clean up expired sessions on startup
    with app.app_context():
        conn = get_db(db_path)
        cleanup_expired_sessions(conn)
        conn.close()

    # Register blueprints
    from .auth import auth_bp
    from .views import views_bp
    from .admin import admin_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(views_bp)
    app.register_blueprint(admin_bp)

    return app


if __name__ == "__main__":
    app = create_app()
    app.run(debug=True, port=5000)
