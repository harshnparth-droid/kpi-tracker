from app.routes.admin import bp as admin_bp
from app.routes.auth import bp as auth_bp
from app.routes.bonus import bp as bonus_bp
from app.routes.health import bp as health_bp
from app.routes.main import bp as main_bp
from app.routes.sales import bp as sales_bp
from app.routes.setup import bp as setup_bp


def register_blueprints(app) -> None:
    app.register_blueprint(health_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(sales_bp)
    app.register_blueprint(bonus_bp)
    app.register_blueprint(setup_bp)
    app.register_blueprint(admin_bp)
