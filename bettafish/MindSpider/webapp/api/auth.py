"""Platform authentication management REST API."""
from datetime import datetime

from flask import Blueprint, request, jsonify, current_app
from flask_sqlalchemy import SQLAlchemy

from ..models.session import PlatformSession
from ..services.login_service import LoginService

auth_bp = Blueprint("auth", __name__)

# Shared login service instance (per-process)
_login_service = LoginService()

ALL_PLATFORMS = ["bilibili", "douyin", "kuaishou", "xiaohongshu", "weibo", "tieba", "zhihu"]


def _get_db() -> SQLAlchemy:
    """Return the SQLAlchemy db instance bound to the current app."""
    return current_app.extensions["sqlalchemy"]


def _serialize_session(session: PlatformSession) -> dict:
    """Convert a PlatformSession ORM object to a JSON-serializable dict."""
    return {
        "platform": session.platform,
        "status": session.status,
        "login_method": session.login_method,
        "last_verified_at": session.last_verified.isoformat() if session.last_verified else None,
    }


@auth_bp.route("/platforms", methods=["GET"])
def list_platforms():
    """Return all 7 platforms with their current login status.

    Platforms without a session record are reported as ``not_logged_in``.
    """
    db = _get_db()

    sessions = db.session.query(PlatformSession).all()
    session_map = {s.platform: s for s in sessions}

    platforms = []
    for p in ALL_PLATFORMS:
        if p in session_map:
            platforms.append(_serialize_session(session_map[p]))
        else:
            platforms.append({
                "platform": p,
                "status": "not_logged_in",
                "login_method": None,
                "last_verified_at": None,
            })

    return jsonify({"success": True, "platforms": platforms})


@auth_bp.route("/<platform>/cookie", methods=["POST"])
def save_cookie(platform):
    """Save or update cookies for a platform.

    Body::

        {
            "cookies": {...},
            "login_method": "qrcode" | "cookie" | "manual"
        }

    Upserts into the ``platform_sessions`` table.
    """
    if platform not in ALL_PLATFORMS:
        return jsonify({"success": False, "error": f"Unknown platform: {platform}"}), 400

    data = request.get_json(force=True, silent=True) or {}
    cookies = data.get("cookies")
    login_method = data.get("login_method", "manual")

    if cookies is None:
        return jsonify({"success": False, "error": "cookies is required"}), 400

    db = _get_db()

    existing = db.session.query(PlatformSession).filter_by(platform=platform).first()
    if existing:
        existing.cookies = cookies
        existing.login_method = login_method
        existing.status = "active"
        existing.last_verified = datetime.now()
    else:
        session = PlatformSession(
            platform=platform,
            cookies=cookies,
            login_method=login_method,
            status="active",
            last_verified=datetime.now(),
        )
        db.session.add(session)

    db.session.commit()

    # Re-fetch to serialize
    existing = db.session.query(PlatformSession).filter_by(platform=platform).first()
    return jsonify({"success": True, "platform": _serialize_session(existing)})


@auth_bp.route("/<platform>/verify", methods=["GET"])
def verify_platform(platform):
    """Return the current login status for a platform.

    Stub implementation -- real cookie validation will be added in a later phase.
    """
    if platform not in ALL_PLATFORMS:
        return jsonify({"success": False, "error": f"Unknown platform: {platform}"}), 400

    db = _get_db()

    session = db.session.query(PlatformSession).filter_by(platform=platform).first()
    if not session:
        return jsonify({
            "success": True,
            "platform": platform,
            "status": "not_logged_in",
            "last_verified_at": None,
        })

    return jsonify({
        "success": True,
        "platform": session.platform,
        "status": session.status,
        "last_verified_at": session.last_verified.isoformat() if session.last_verified else None,
    })


@auth_bp.route("/<platform>", methods=["DELETE"])
def delete_session(platform):
    """Clear the login session for a platform."""
    if platform not in ALL_PLATFORMS:
        return jsonify({"success": False, "error": f"Unknown platform: {platform}"}), 400

    db = _get_db()

    session = db.session.query(PlatformSession).filter_by(platform=platform).first()
    if not session:
        return jsonify({"success": False, "error": "No session found for this platform"}), 404

    db.session.delete(session)
    db.session.commit()

    return jsonify({"success": True, "platform": platform})


@auth_bp.route("/<platform>/start-login", methods=["POST"])
def start_login(platform):
    """Start a login session for a platform.

    Body: {"method": "qrcode"} or {"method": "sms"}
    """
    if platform not in ALL_PLATFORMS:
        return jsonify({"success": False, "error": f"Unknown platform: {platform}"}), 400

    data = request.get_json(force=True, silent=True) or {}
    method = data.get("method", "qrcode")
    if method not in ("qrcode", "sms"):
        return jsonify({"success": False, "error": "method must be qrcode or sms"}), 400

    result = _login_service.start_login(platform, method)
    return jsonify({"success": True, **result})


@auth_bp.route("/<platform>/login-status", methods=["GET"])
def login_status(platform):
    """Poll the current login status for a platform."""
    if platform not in ALL_PLATFORMS:
        return jsonify({"success": False, "error": f"Unknown platform: {platform}"}), 400

    state = _login_service.get_login_status(platform)
    return jsonify({"success": True, **state})


@auth_bp.route("/<platform>/send-sms", methods=["POST"])
def send_sms(platform):
    """Send SMS verification code to a phone number.

    Body: {"phone": "13800138000"}
    """
    if platform not in ALL_PLATFORMS:
        return jsonify({"success": False, "error": f"Unknown platform: {platform}"}), 400

    data = request.get_json(force=True, silent=True) or {}
    phone = data.get("phone", "").strip()
    if not phone:
        return jsonify({"success": False, "error": "phone is required"}), 400

    result = _login_service.send_sms(platform, phone)
    return jsonify(result)


@auth_bp.route("/<platform>/verify-sms", methods=["POST"])
def verify_sms(platform):
    """Submit SMS verification code.

    Body: {"code": "123456"}
    """
    if platform not in ALL_PLATFORMS:
        return jsonify({"success": False, "error": f"Unknown platform: {platform}"}), 400

    data = request.get_json(force=True, silent=True) or {}
    code = data.get("code", "").strip()
    if not code:
        return jsonify({"success": False, "error": "code is required"}), 400

    result = _login_service.verify_sms(platform, code)
    return jsonify(result)


@auth_bp.route("/<platform>/cancel-login", methods=["POST"])
def cancel_login(platform):
    """Cancel an in-progress login session."""
    if platform not in ALL_PLATFORMS:
        return jsonify({"success": False, "error": f"Unknown platform: {platform}"}), 400

    result = _login_service.cancel_login(platform)
    return jsonify(result)
