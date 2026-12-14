from .auth import bp as auth_bp
from .billing import bp as billing_bp
from .main import bp as main_bp
from .products import bp as products_bp
from .reports_routes import bp as reports_bp


def register_routes(app):
    for bp in (main_bp, auth_bp, products_bp, billing_bp, reports_bp):
        app.register_blueprint(bp)
