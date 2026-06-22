"""Cookie persistence service — reads/writes platform_sessions table."""

import json
from datetime import datetime

from flask import current_app
from flask_sqlalchemy import SQLAlchemy

from ..models.session import PlatformSession

ALL_PLATFORMS = ["bilibili", "douyin", "kuaishou", "xiaohongshu", "weibo", "tieba", "zhihu"]


def _get_db() -> SQLAlchemy:
    return current_app.extensions["sqlalchemy"]


class CookieManager:
    """Manages platform login cookies via the platform_sessions table."""

    def get_cookies(self, platform: str) -> dict | None:
        """Get saved cookies for a platform. Returns parsed dict or None."""
        db = _get_db()
        session = db.session.query(PlatformSession).filter_by(platform=platform).first()
        if session is None or session.cookies is None:
            return None
        # cookies column is JSON type, so SQLAlchemy already deserializes it
        if isinstance(session.cookies, dict):
            return session.cookies
        # Fallback: parse JSON string if stored as text
        try:
            return json.loads(session.cookies)
        except (json.JSONDecodeError, TypeError):
            return None

    def save_cookies(self, platform: str, cookies: dict | str, method: str = "qrcode"):
        """Save cookies for a platform. Upsert: create or update."""
        db = _get_db()

        # Normalize cookies to dict
        if isinstance(cookies, str):
            try:
                cookies_dict = json.loads(cookies)
            except json.JSONDecodeError:
                cookies_dict = {"raw": cookies}
        else:
            cookies_dict = cookies

        session = db.session.query(PlatformSession).filter_by(platform=platform).first()
        if session is None:
            # Create new record
            session = PlatformSession(
                platform=platform,
                cookies=cookies_dict,
                login_method=method,
                status="active",
                last_verified=datetime.now(),
                updated_at=datetime.now(),
            )
            db.session.add(session)
        else:
            # Update existing record
            session.cookies = cookies_dict
            session.login_method = method
            session.status = "active"
            session.last_verified = datetime.now()
            session.updated_at = datetime.now()

        db.session.commit()

    def verify_status(self, platform: str) -> str:
        """Check if platform cookies are valid. Returns 'active', 'expired', or 'unknown'.

        For now, returns the stored status. In future, can make actual HTTP
        request to verify the session is still alive.
        """
        db = _get_db()
        session = db.session.query(PlatformSession).filter_by(platform=platform).first()
        if session is None:
            return "unknown"
        return session.status or "unknown"

    def get_all_platforms(self) -> list[dict]:
        """Return all 7 platforms with their login status."""
        db = _get_db()

        # Query all existing sessions
        existing = db.session.query(PlatformSession).all()
        existing_map = {s.platform: s for s in existing}

        result = []
        for platform in ALL_PLATFORMS:
            session = existing_map.get(platform)
            if session:
                result.append({
                    "platform": platform,
                    "status": session.status or "unknown",
                    "login_method": session.login_method or "",
                    "last_verified_at": session.last_verified.isoformat() if session.last_verified else None,
                })
            else:
                result.append({
                    "platform": platform,
                    "status": "unknown",
                    "login_method": "",
                    "last_verified_at": None,
                })

        return result
