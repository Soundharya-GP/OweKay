from flasgger import Swagger
from flask import Flask

from app.config import Config
from app.extensions import csrf, db, jwt
from app.routes.auth_routes import auth_bp
from app.routes.expense_routes import expense_bp
from app.routes.group_routes import group_bp
from app.routes.health import health_bp
from app.routes.me_routes import me_bp
from app.routes.pay_routes import pay_bp
from app.routes.user_routes import user_bp
from app.routes.web_routes import web_bp
from app.utils.errors import register_error_handlers
from app.utils.money import format_inr


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    db.init_app(app)
    jwt.init_app(app)
    csrf.init_app(app)

    app.jinja_env.filters["inr"] = format_inr

    register_error_handlers(app)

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
    app.register_blueprint(pay_bp)
    app.register_blueprint(web_bp)

    # Exempt JWT API blueprints and public /pay routes from CSRF checks
    for bp in (health_bp, auth_bp, me_bp, user_bp, group_bp, expense_bp, pay_bp):
        csrf.exempt(bp)

    swagger_template = {
        "swagger": "2.0",
        "info": {
            "title": "OweKay API",
            "description": "Splitwise-style expense sharing, balances, UPI settle-up links, and settlements backend.",
            "version": "1.0",
        },
        "securityDefinitions": {
            "Bearer": {
                "type": "apiKey",
                "in": "header",
                "name": "Authorization",
                "description": "Type: Bearer <your token>",
            }
        },
        "definitions": {
            "Error": {
                "type": "object",
                "properties": {
                    "error": {"type": "string", "example": "Invalid request"},
                    "code": {"type": "integer", "example": 400},
                },
            }
        },
    }
    Swagger(app, template=swagger_template)

    return app
