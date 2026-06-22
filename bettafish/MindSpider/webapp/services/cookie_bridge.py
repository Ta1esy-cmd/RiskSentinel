"""Bridge between webapp cookie storage and MediaCrawler cookie format.

Reads cookies from platform_sessions table and prepares them for
MediaCrawler's cookie login mode.
"""

from typing import Optional

from .cookie_manager import CookieManager

# Key cookies that indicate login for each platform
KEY_COOKIES = {
    "douyin": ["LOGIN_STATUS", "sessionid"],
    "xiaohongshu": ["web_session"],
    "bilibili": ["SESSDATA", "DedeUserID"],
    "weibo": ["SUB", "SSOLoginState"],
    "kuaishou": ["passToken", "userId"],
    "tieba": ["BDUSS", "STOKEN"],
    "zhihu": ["z_c0"],
}


def get_cookie_string(platform: str) -> Optional[str]:
    """Get cookies for a platform as a cookie string for MediaCrawler.

    Returns None if no active cookies or key cookies are missing.
    """
    mgr = CookieManager()
    cookies = mgr.get_cookies(platform)
    if not cookies:
        return None

    # Check if key login cookies are present
    key_cookies = KEY_COOKIES.get(platform, [])
    has_login_cookie = any(cookies.get(k) for k in key_cookies)
    if not has_login_cookie:
        return None

    # Convert dict to cookie string: "name1=value1; name2=value2"
    parts = [f"{k}={v}" for k, v in cookies.items() if v]
    return ";".join(parts) if parts else None


def has_active_cookies(platform: str) -> bool:
    """Check if a platform has active login cookies in the database."""
    return get_cookie_string(platform) is not None
