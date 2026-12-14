import os

from flask import Flask, jsonify, render_template, request

import database
import utils
from config import Config
from routes import register_routes


def create_app(config_object=Config):
    app = Flask(__name__)
    app.config.from_object(config_object)

    database.init_app(app)
    utils.init_app(app)
    register_routes(app)

    def wants_json():
        return request.path.startswith("/api") or request.is_json or request.path.endswith("/checkout")

    @app.errorhandler(400)
    def bad_request(_e):
        msg = "Your session expired or the form was out of date. Refresh the page and try again."
        return (jsonify(error=msg), 400) if wants_json() else (render_template("error.html", code=400, message=msg), 400)

    @app.errorhandler(404)
    def not_found(_e):
        msg = "We couldn't find that page."
        return (jsonify(error=msg), 404) if wants_json() else (render_template("error.html", code=404, message=msg), 404)

    @app.errorhandler(413)
    def too_big(_e):
        return render_template("error.html", code=413, message="That file is too large (2 MB max)."), 413

    @app.errorhandler(500)
    def server_error(_e):
        msg = "Something went wrong on our side. Nothing was lost - please try again."
        return (jsonify(error=msg), 500) if wants_json() else (render_template("error.html", code=500, message=msg), 500)

    return app


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    create_app().run(host="127.0.0.1", port=port, debug=os.environ.get("FLASK_DEBUG", "1") == "1")
