from flask import Flask, jsonify

from app.config import Config
from app.extensions import db, jwt
from app.routes.auth_routes import auth_bp
from app.routes.expense_routes import expense_bp
from app.routes.group_routes import group_bp
from app.routes.health import health_bp
from app.routes.me_routes import me_bp
from app.routes.user_routes import user_bp


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    db.init_app(app)
    jwt.init_app(app)

    @jwt.unauthorized_loader
    def handle_missing_token(reason):
        return jsonify({"error": "Missing authorization token"}), 401

    @jwt.invalid_token_loader
    def handle_invalid_token(reason):
        return jsonify({"error": "Invalid authorization token"}), 401

    @jwt.expired_token_loader
    def handle_expired_token(jwt_header, jwt_payload):
        return jsonify({"error": "Token has expired"}), 401

    # Import models so SQLAlchemy registers them before create_all() runs
    from app.models.activity import Activity  # noqa: F401
    from app.models.expense import Expense  # noqa: F401
    from app.models.expense_split import ExpenseSplit  # noqa: F401
    from app.models.group import Group  # noqa: F401
    from app.models.group_member import GroupMember  # noqa: F401
    from app.models.settlement import Settlement  # noqa: F401
    from app.models.user import User  # noqa: F401

    with app.app_context():
        db.create_all()

    app.register_blueprint(health_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(me_bp)
    app.register_blueprint(user_bp)
    app.register_blueprint(group_bp)
    app.register_blueprint(expense_bp)

    return app
