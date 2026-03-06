"""
app.py — OSINT Dashboard Flask Application Entry Point
"""

import logging
import sys
from flask import Flask, jsonify
from config import config

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)


def create_app():
    app = Flask(__name__)
    app.config["SECRET_KEY"] = config.SECRET_KEY
    app.config["DEBUG"] = config.DEBUG

    @app.after_request
    def add_cors_headers(response):
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Methods"] = "GET,POST,OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type,Authorization"
        return response

    @app.route("/", methods=["OPTIONS"])
    @app.route("/<path:path>", methods=["OPTIONS"])
    def handle_options(path=""):
        return "", 204

    # Module 1 — Search Engine
    from module1_search.search_engine import search_bp
    app.register_blueprint(search_bp)
    logger.info("Module 1 — Search Engine registered at /api/search")

    # Module 2 — News Collector
    from module2_news.news_collector import news_bp
    app.register_blueprint(news_bp)
    logger.info("Module 2 — News Collector registered at /api/news")
   # Module 3 — Social Collector
    from module3_social.social_collector import social_bp
    app.register_blueprint(social_bp)
    logger.info("Module 3 — Social Collector registered at /api/social")
    # Module 4 — Maps Collector
    from module4_maps.maps_collector import maps_bp
    app.register_blueprint(maps_bp)
    logger.info("Module 4 — Maps Collector registered at /api/maps")
    # Module 5 — Trends Collector
    from module5_trends.trends_collector import trends_bp
    app.register_blueprint(trends_bp)
    logger.info("Module 5 — Trends Collector registered at /api/trends")
    # Module 6 — Claude AI Analyser
    from module6_analyser.analyser import analyser_bp
    app.register_blueprint(analyser_bp)
    logger.info("Module 6 — Claude AI Analyser registered at /api/analyse")
     # Module 7 — Database and Caching
    from module7_database.database import database_bp
    app.register_blueprint(database_bp)
    logger.info("Module 7 — Database registered at /api/database")
    # Module 8 — React frontend served from /
    import os as _os
    frontend_build = _os.path.join(_os.path.dirname(_os.path.dirname(
        _os.path.abspath(__file__))), 'frontend', 'build')
    if _os.path.exists(frontend_build):
        from flask import send_from_directory
        @app.route('/', defaults={'path': ''})
        @app.route('/<path:path>')
        def serve_react(path):
            if path and _os.path.exists(_os.path.join(frontend_build, path)):
                return send_from_directory(frontend_build, path)
            return send_from_directory(frontend_build, 'index.html')
        logger.info("Module 8 — React frontend registered")


    @app.route("/api/health", methods=["GET"])
    def health():
        return jsonify({
            "status": "ok",
            "app": "OSINT Intelligence Dashboard",
            "version": "1.0.0",
            "config": config.as_dict(),
        }), 200

    @app.errorhandler(404)
    def not_found(e):
        return jsonify({"error": "Endpoint not found", "status": 404}), 404

    @app.errorhandler(500)
    def internal_error(e):
        return jsonify({"error": "Internal server error", "status": 500}), 500

    return app


if __name__ == "__main__":
    app = create_app()
    logger.info("OSINT Dashboard starting on port %d", config.PORT)
    app.run(host="0.0.0.0", port=config.PORT, debug=config.DEBUG)