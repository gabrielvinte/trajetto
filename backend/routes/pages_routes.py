from flask import Blueprint, current_app, send_from_directory

pages_bp = Blueprint("pages", __name__)


@pages_bp.get("/")
def index():
    return send_from_directory(current_app.static_folder + "/react", "index.html")
