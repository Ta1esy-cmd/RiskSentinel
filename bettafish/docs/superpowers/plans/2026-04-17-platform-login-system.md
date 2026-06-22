# Platform Login System Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Enable proactive platform login from the Cookie Management page using QR code scanning and SMS verification, and fix crawl tasks to use saved cookies.

**Architecture:** A LoginWorker subprocess runs Playwright browser automation, communicating with Flask via JSON state/command files. LoginService manages these subprocesses. After login, cookies are saved to `platform_sessions` table and reused by crawl tasks. Frontend gets a redesigned LoginManager.vue with QR code display and SMS form.

**Tech Stack:** Python 3, Playwright (async), Flask, subprocess IPC via JSON files, Vue 3 + Element Plus

**Spec:** `docs/superpowers/specs/2026-04-17-platform-login-system-design.md`

---

### Task 1: LoginWorker — Platform Config + QR Code Login

**Files:**
- Create: `MindSpider/webapp/services/login_worker.py`

This is a standalone script that runs as a subprocess. It uses Playwright to launch a real Chrome browser, navigate to the platform login page, extract the QR code image, and poll for login completion.

**Context for the implementer:**
- The project is at `d:\文件\IEEE\备份1\BettaFish-main\BettaFish-main\`
- MediaCrawler is at `MindSpider/DeepSentimentCrawling/MediaCrawler/`
- Browser data dirs are at `MindSpider/DeepSentimentCrawling/MediaCrawler/browser_data/{platform}_user_data_dir/` where platform is the short name (dy, xhs, bili, wb, ks, tieba, zhihu)
- This project has no test framework. Verify manually.
- Playwright is already installed (used by MediaCrawler).
- The `cookies` column in `platform_sessions` table is JSON type.

- [ ] **Step 1: Create login_worker.py with platform config dict and imports**

Create `MindSpider/webapp/services/login_worker.py` with:

```python
#!/usr/bin/env python3
"""
LoginWorker — standalone subprocess for platform login via Playwright.

Usage:
    python login_worker.py --platform douyin --method qrcode --state-file /tmp/douyin_state.json --cmd-file /tmp/douyin_cmd.json

IPC Protocol:
    State file (worker writes, Flask reads):
        {"status": "launching"}
        {"status": "qr_ready", "qr_code": "data:image/png;base64,..."}
        {"status": "sms_form_ready"}
        {"status": "sms_sent"}
        {"status": "logged_in", "cookies": {"name": "value", ...}}
        {"status": "failed", "error": "message"}

    Command file (Flask writes, worker reads):
        {"action": "send_sms", "phone": "13800138000"}
        {"action": "verify_sms", "code": "123456"}
        {"action": "cancel"}
"""

import argparse
import asyncio
import base64
import json
import os
import sys
import time
from pathlib import Path
from typing import Optional

# Add project paths
PROJECT_ROOT = Path(__file__).resolve().parents[3]
MEDIACRAWLER_ROOT = PROJECT_ROOT / "MindSpider" / "DeepSentimentCrawling" / "MediaCrawler"
if str(MEDIACRAWLER_ROOT) not in sys.path:
    sys.path.insert(0, str(MEDIACRAWLER_ROOT))

from playwright.async_api import async_playwright, BrowserContext, Page

# --- Platform Configuration ---
# Short names used by MediaCrawler: dy, xhs, bili, wb, ks, tieba, zhihu
PLATFORM_CONFIG = {
    "douyin": {
        "short_name": "dy",
        "login_url": "https://www.douyin.com",
        "qr_selector": "xpath=//div[@id='animate_qrcode_container']//img",
        "login_button": None,  # auto-popup
        "sms_tab": "xpath=//li[text()='验证码登录']",
        "sms_form": "xpath=//article[@class='web-login-mobile-code']",
        "phone_input": "xpath=//input[@placeholder='手机号']",
        "send_code_btn": "xpath=//span[text()='获取验证码']",
        "code_input": "xpath=//input[@placeholder='请输入验证码']",
        "submit_btn": "xpath=//button[@class='web-login-button']",
    },
    "xiaohongshu": {
        "short_name": "xhs",
        "login_url": "https://www.xiaohongshu.com",
        "qr_selector": "xpath=//img[@class='qrcode-img']",
        "login_button": "xpath=//*[@id='app']/div[1]/div[2]/div[1]/ul/div[1]/button",
        "sms_tab": 'xpath=//div[@class="login-container"]//div[@class="other-method"]/div[1]',
        "sms_form": "div.login-container",
        "phone_input": "label.phone > input",
        "send_code_btn": "label.auth-code > span",
        "code_input": "label.auth-code > input",
        "submit_btn": "div.input-container > button",
        "agree_btn": "xpath=//div[@class='agreements']//*[local-name()='svg']",
    },
    "bilibili": {
        "short_name": "bili",
        "login_url": "https://www.bilibili.com",
        "qr_selector": "//div[@class='login-scan-box']//img",
        "login_button": "xpath=//div[@class='right-entry__outside go-login-btn']//div",
    },
    "weibo": {
        "short_name": "wb",
        "login_url": "https://passport.weibo.com/sso/signin?entry=miniblog&source=miniblog",
        "qr_selector": "xpath=//img[@class='w-full h-full']",
        "login_button": None,
    },
    "kuaishou": {
        "short_name": "ks",
        "login_url": "https://www.kuaishou.com?isHome=1",
        "qr_selector": "//div[@class='qrcode-img']//img",
        "login_button": "xpath=//p[text()='登录']",
    },
    "tieba": {
        "short_name": "tieba",
        "login_url": "https://tieba.baidu.com",
        "qr_selector": "xpath=//img[@class='tang-pass-qrcode-img']",
        "login_button": "xpath=//li[@class='u_login']",
    },
    "zhihu": {
        "short_name": "zhihu",
        "login_url": "https://www.zhihu.com",
        "qr_selector": "canvas.Qrcode-qrcode",
        "login_button": None,
        "qr_is_canvas": True,  # zhihu uses canvas, not img
    },
}


def write_state(state_file: str, data: dict):
    """Write state to JSON file atomically."""
    tmp = state_file + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(tmp, state_file)


def read_cmd(cmd_file: str) -> Optional[dict]:
    """Read command from JSON file. Returns None if no valid command."""
    try:
        if os.path.exists(cmd_file):
            with open(cmd_file, "r", encoding="utf-8") as f:
                return json.load(f)
    except (json.JSONDecodeError, OSError):
        pass
    return None


def clear_cmd(cmd_file: str):
    """Clear the command file."""
    try:
        if os.path.exists(cmd_file):
            os.remove(cmd_file)
    except OSError:
        pass
```

- [ ] **Step 2: Add login state check functions**

Append to `login_worker.py`:

```python
async def check_login(page: Page, context: BrowserContext, platform: str) -> bool:
    """Check if user is logged in. Platform-specific detection."""
    cookies = await context.cookies()
    cookie_dict = {c["name"]: c["value"] for c in cookies}

    if platform == "douyin":
        # Check localStorage
        for p in context.pages:
            try:
                ls = await p.evaluate("() => window.localStorage")
                if ls.get("HasUserLogin") == "1":
                    return True
            except Exception:
                pass
        return cookie_dict.get("LOGIN_STATUS") == "1"

    elif platform == "xiaohongshu":
        try:
            visible = await page.is_visible(
                "xpath=//a[contains(@href, '/user/profile/')]//span[text()='我']",
                timeout=500,
            )
            if visible:
                return True
        except Exception:
            pass
        return False

    elif platform == "bilibili":
        return bool(cookie_dict.get("SESSDATA") or cookie_dict.get("DedeUserID"))

    elif platform == "weibo":
        return bool(cookie_dict.get("SSOLoginState"))

    elif platform == "kuaishou":
        return bool(cookie_dict.get("passToken"))

    elif platform == "tieba":
        return bool(cookie_dict.get("STOKEN") or cookie_dict.get("PTOKEN"))

    elif platform == "zhihu":
        return bool(cookie_dict.get("z_c0"))

    return False


async def extract_qr_code(page: Page, config: dict) -> str:
    """Extract QR code image as base64 data URI."""
    selector = config["qr_selector"]
    is_canvas = config.get("qr_is_canvas", False)

    if is_canvas:
        # For platforms using canvas (zhihu)
        canvas = await page.wait_for_selector(selector, timeout=15000)
        screenshot = await canvas.screenshot()
        b64 = base64.b64encode(screenshot).decode("utf-8")
        return f"data:image/png;base64,{b64}"

    # For platforms using <img> element
    element = await page.wait_for_selector(selector, timeout=15000)
    src = str(await element.get_property("src"))

    if src.startswith("data:"):
        return src

    # Fetch URL-based QR code image
    import httpx
    async with httpx.AsyncClient(follow_redirects=True) as client:
        resp = await client.get(src)
        if resp.status_code == 200:
            b64 = base64.b64encode(resp.content).decode("utf-8")
            return f"data:image/png;base64,{b64}"

    # Fallback: screenshot the element
    screenshot = await element.screenshot()
    b64 = base64.b64encode(screenshot).decode("utf-8")
    return f"data:image/png;base64,{b64}"
```

- [ ] **Step 3: Add QR code login flow**

Append to `login_worker.py`:

```python
async def do_qr_login(page: Page, context: BrowserContext, platform: str,
                      config: dict, state_file: str):
    """Execute QR code login flow."""
    # Click login button if needed
    login_btn = config.get("login_button")
    if login_btn:
        try:
            await page.click(login_btn, timeout=5000)
            await asyncio.sleep(1)
        except Exception:
            pass  # May auto-popup

    # Extract QR code
    try:
        qr_code = await extract_qr_code(page, config)
        write_state(state_file, {"status": "qr_ready", "qr_code": qr_code})
    except Exception as e:
        write_state(state_file, {"status": "failed", "error": f"QR code not found: {e}"})
        return

    # Poll for login completion (max 600 seconds = 10 minutes)
    for _ in range(600):
        if check_cancel(state_file):
            return

        if await check_login(page, context, platform):
            cookies = await context.cookies()
            cookie_dict = {c["name"]: c["value"] for c in cookies}
            write_state(state_file, {
                "status": "logged_in",
                "cookies": cookie_dict,
            })
            return

        await asyncio.sleep(1)

    write_state(state_file, {"status": "failed", "error": "Login timeout (10 minutes)"})


def check_cancel(state_file: str) -> bool:
    """Check if state file has been externally set to cancel."""
    try:
        with open(state_file, "r") as f:
            data = json.load(f)
            return data.get("status") == "cancelled"
    except Exception:
        return False
```

- [ ] **Step 4: Add SMS login flow (douyin + xiaohongshu only)**

Append to `login_worker.py`:

```python
async def do_sms_login(page: Page, context: BrowserContext, platform: str,
                       config: dict, state_file: str, cmd_file: str):
    """Execute SMS verification code login flow."""
    # Click login button if needed
    login_btn = config.get("login_button")
    if login_btn:
        try:
            await page.click(login_btn, timeout=5000)
            await asyncio.sleep(1)
        except Exception:
            pass

    # Click SMS tab
    sms_tab = config.get("sms_tab")
    if not sms_tab:
        write_state(state_file, {"status": "failed", "error": f"{platform} does not support SMS login"})
        return

    try:
        await page.click(sms_tab, timeout=5000)
        await asyncio.sleep(1)
    except Exception:
        write_state(state_file, {"status": "failed", "error": "SMS tab not found"})
        return

    write_state(state_file, {"status": "sms_form_ready"})

    # Wait for phone number command
    phone = await wait_for_command(cmd_file, "send_sms", timeout=120)
    if not phone:
        write_state(state_file, {"status": "failed", "error": "Phone number timeout"})
        return

    phone_value = phone.get("phone", "")
    if not phone_value:
        write_state(state_file, {"status": "failed", "error": "No phone number provided"})
        return

    # Enter phone number
    try:
        await page.fill(config["phone_input"], phone_value)
        await asyncio.sleep(0.5)
    except Exception as e:
        write_state(state_file, {"status": "failed", "error": f"Phone input failed: {e}"})
        return

    # Click send code
    try:
        await page.click(config["send_code_btn"])
        await asyncio.sleep(2)
    except Exception as e:
        write_state(state_file, {"status": "failed", "error": f"Send code failed: {e}"})
        return

    write_state(state_file, {"status": "sms_sent"})
    clear_cmd(cmd_file)

    # Wait for SMS code command
    code_cmd = await wait_for_command(cmd_file, "verify_sms", timeout=120)
    if not code_cmd:
        write_state(state_file, {"status": "failed", "error": "SMS code timeout"})
        return

    code_value = code_cmd.get("code", "")
    if not code_value:
        write_state(state_file, {"status": "failed", "error": "No SMS code provided"})
        return

    # Enter code
    try:
        await page.fill(config["code_input"], code_value)
        await asyncio.sleep(0.5)
    except Exception as e:
        write_state(state_file, {"status": "failed", "error": f"Code input failed: {e}"})
        return

    # Click agree button (xiaohongshu requires this)
    agree_btn = config.get("agree_btn")
    if agree_btn:
        try:
            await page.click(agree_btn, timeout=2000)
            await asyncio.sleep(0.3)
        except Exception:
            pass

    # Click submit
    try:
        await page.click(config["submit_btn"])
        await asyncio.sleep(3)
    except Exception as e:
        write_state(state_file, {"status": "failed", "error": f"Submit failed: {e}"})
        return

    # Poll for login completion
    for _ in range(60):
        if await check_login(page, context, platform):
            cookies = await context.cookies()
            cookie_dict = {c["name"]: c["value"] for c in cookies}
            write_state(state_file, {
                "status": "logged_in",
                "cookies": cookie_dict,
            })
            return
        await asyncio.sleep(1)

    write_state(state_file, {"status": "failed", "error": "SMS login timeout"})


async def wait_for_command(cmd_file: str, expected_action: str, timeout: int = 120) -> Optional[dict]:
    """Wait for a specific command in the command file."""
    for _ in range(timeout):
        cmd = read_cmd(cmd_file)
        if cmd and cmd.get("action") == expected_action:
            return cmd
        await asyncio.sleep(1)
    return None
```

- [ ] **Step 5: Add main entry point with browser launch**

Append to `login_worker.py`:

```python
async def main():
    parser = argparse.ArgumentParser(description="Platform Login Worker")
    parser.add_argument("--platform", required=True, choices=PLATFORM_CONFIG.keys())
    parser.add_argument("--method", required=True, choices=["qrcode", "sms"])
    parser.add_argument("--state-file", required=True, help="Path to state JSON file")
    parser.add_argument("--cmd-file", required=True, help="Path to command JSON file")
    args = parser.parse_args()

    platform = args.platform
    method = args.method
    state_file = args.state_file
    cmd_file = args.cmd_file
    config = PLATFORM_CONFIG[platform]

    write_state(state_file, {"status": "launching"})

    # Browser data dir — reuse MediaCrawler's browser_data for cookie sharing
    browser_data_dir = os.path.join(
        str(MEDIACRAWLER_ROOT), "browser_data",
        f"{config['short_name']}_user_data_dir"
    )
    os.makedirs(browser_data_dir, exist_ok=True)

    async with async_playwright() as p:
        try:
            context = await p.chromium.launch_persistent_context(
                user_data_dir=browser_data_dir,
                headless=False,
                channel="chrome",
                viewport={"width": 1280, "height": 800},
                locale="zh-CN",
            )
            page = context.pages[0] if context.pages else await context.new_page()

            # Navigate to login page
            await page.goto(config["login_url"], wait_until="domcontentloaded", timeout=30000)
            await asyncio.sleep(2)

            if method == "qrcode":
                await do_qr_login(page, context, platform, config, state_file)
            elif method == "sms":
                await do_sms_login(page, context, platform, config, state_file, cmd_file)

            # Wait a moment for cookies to settle, then close
            await asyncio.sleep(3)
            await context.close()

        except Exception as e:
            write_state(state_file, {"status": "failed", "error": str(e)})


if __name__ == "__main__":
    asyncio.run(main())
```

- [ ] **Step 6: Verify the worker runs without import errors**

Run:
```bash
cd "d:/文件/IEEE/备份1/BettaFish-main/BettaFish-main"
python MindSpider/webapp/services/login_worker.py --help
```
Expected: Shows argparse help text with `--platform`, `--method`, `--state-file`, `--cmd-file` arguments.

- [ ] **Step 7: Commit**

```bash
git add MindSpider/webapp/services/login_worker.py
git commit -m "feat: add LoginWorker subprocess for platform QR/SMS login"
```

---

### Task 2: LoginService — Flask Integration Layer

**Files:**
- Create: `MindSpider/webapp/services/login_service.py`

This service manages LoginWorker subprocesses. It starts workers, reads their state files, writes commands, and saves cookies to the database.

**Context for the implementer:**
- Flask app factory is at `MindSpider/webapp/app.py`, uses `create_app()`
- DB is accessed via `current_app.extensions["sqlalchemy"]`
- `CookieManager` at `MindSpider/webapp/services/cookie_manager.py` already handles cookie CRUD
- Temp files go in `MindSpider/webapp/tmp/` (create if missing)
- Only one login per platform at a time (enforced by the service)

- [ ] **Step 1: Create login_service.py**

Create `MindSpider/webapp/services/login_service.py`:

```python
"""Manages LoginWorker subprocesses for platform login."""

import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from flask import current_app
from loguru import logger

from .cookie_manager import CookieManager

# Temp dir for state/command files
TMP_DIR = Path(__file__).parent.parent / "tmp"


class LoginService:
    """Manages platform login via LoginWorker subprocesses."""

    def __init__(self):
        self._active_logins: dict[str, subprocess.Popen] = {}
        TMP_DIR.mkdir(exist_ok=True)

    def _state_path(self, platform: str) -> str:
        return str(TMP_DIR / f"{platform}_state.json")

    def _cmd_path(self, platform: str) -> str:
        return str(TMP_DIR / f"{platform}_cmd.json")

    def start_login(self, platform: str, method: str = "qrcode") -> dict:
        """Start a login worker for the given platform.

        Returns dict with login_id and initial status.
        """
        # Cancel any existing login for this platform
        if platform in self._active_logins:
            self.cancel_login(platform)

        state_file = self._state_path(platform)
        cmd_file = self._cmd_path(platform)

        # Clear previous state
        for f in [state_file, cmd_file]:
            if os.path.exists(f):
                os.remove(f)

        # Launch worker subprocess
        worker_script = str(Path(__file__).parent / "login_worker.py")
        cmd = [
            sys.executable, worker_script,
            "--platform", platform,
            "--method", method,
            "--state-file", state_file,
            "--cmd-file", cmd_file,
        ]

        logger.info(f"LoginService: starting worker for {platform} ({method})")
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self._active_logins[platform] = proc

        return {
            "login_id": f"{platform}_{int(time.time())}",
            "status": "launching",
        }

    def get_login_status(self, platform: str) -> dict:
        """Read the state file for the platform's active login."""
        state_file = self._state_path(platform)

        if not os.path.exists(state_file):
            # Check if process is still running
            proc = self._active_logins.get(platform)
            if proc and proc.poll() is None:
                return {"status": "launching"}
            return {"status": "none"}

        try:
            with open(state_file, "r", encoding="utf-8") as f:
                state = json.load(f)
        except (json.JSONDecodeError, OSError):
            return {"status": "launching"}

        status = state.get("status", "launching")

        # If login completed or failed, clean up process
        if status in ("logged_in", "failed"):
            self._cleanup_process(platform)
            # Save cookies to DB if logged in
            if status == "logged_in" and "cookies" in state:
                self._save_cookies(platform, state["cookies"])
                # Clean up state file after saving
                try:
                    os.remove(state_file)
                except OSError:
                    pass

        return state

    def send_sms(self, platform: str, phone: str) -> dict:
        """Write send_sms command to the platform's cmd file."""
        cmd_file = self._cmd_path(platform)
        cmd = {"action": "send_sms", "phone": phone}
        with open(cmd_file, "w", encoding="utf-8") as f:
            json.dump(cmd, f)
        return {"success": True, "action": "send_sms"}

    def verify_sms(self, platform: str, code: str) -> dict:
        """Write verify_sms command to the platform's cmd file."""
        cmd_file = self._cmd_path(platform)
        cmd = {"action": "verify_sms", "code": code}
        with open(cmd_file, "w", encoding="utf-8") as f:
            json.dump(cmd, f)
        return {"success": True, "action": "verify_sms"}

    def cancel_login(self, platform: str) -> dict:
        """Kill the login worker subprocess and clean up files."""
        self._cleanup_process(platform)
        # Remove state and command files
        for f in [self._state_path(platform), self._cmd_path(platform)]:
            try:
                if os.path.exists(f):
                    os.remove(f)
            except OSError:
                pass
        return {"success": True, "action": "cancelled"}

    def _cleanup_process(self, platform: str):
        """Terminate and clean up the subprocess for a platform."""
        proc = self._active_logins.pop(platform, None)
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()

    def _save_cookies(self, platform: str, cookies: dict):
        """Save extracted cookies to platform_sessions table."""
        try:
            cookie_mgr = CookieManager()
            cookie_mgr.save_cookies(platform, cookies, method="qrcode")
            logger.info(f"LoginService: saved cookies for {platform}")
        except Exception as e:
            logger.error(f"LoginService: failed to save cookies for {platform}: {e}")

    def cleanup_stale_files(self):
        """Remove state/command files older than 30 minutes."""
        cutoff = time.time() - 1800
        for f in TMP_DIR.glob("*_state.json"):
            if f.stat().st_mtime < cutoff:
                f.unlink(missing_ok=True)
        for f in TMP_DIR.glob("*_cmd.json"):
            if f.stat().st_mtime < cutoff:
                f.unlink(missing_ok=True)
```

- [ ] **Step 2: Verify import works**

Run:
```bash
cd "d:/文件/IEEE/备份1/BettaFish-main/BettaFish-main"
python -c "from MindSpider.webapp.services.login_service import LoginService; print('OK')"
```
Expected: prints "OK"

- [ ] **Step 3: Commit**

```bash
git add MindSpider/webapp/services/login_service.py
git commit -m "feat: add LoginService for managing login worker subprocesses"
```

---

### Task 3: API Endpoints — 5 New Login Routes

**Files:**
- Modify: `MindSpider/webapp/api/auth.py`

Add 5 new endpoints to the existing auth blueprint for the login flow.

**Context for the implementer:**
- Existing `auth.py` is at `MindSpider/webapp/api/auth.py` (147 lines)
- It already has `auth_bp = Blueprint("auth", __name__)` and `ALL_PLATFORMS` list
- Existing routes: GET `/platforms`, POST `/<platform>/cookie`, GET `/<platform>/verify`, DELETE `/<platform>`
- LoginService is a per-request service (no shared state across workers needed for v1)
- The blueprint is registered at `/api/v1/auth` (check `app.py` registration)

- [ ] **Step 1: Add LoginService import and instantiate shared service**

At the top of `MindSpider/webapp/api/auth.py`, after the existing imports, add:

```python
from ..services.login_service import LoginService

# Shared login service instance (per-process)
_login_service = LoginService()
```

- [ ] **Step 2: Add start-login endpoint**

Append to `MindSpider/webapp/api/auth.py`:

```python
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
```

- [ ] **Step 3: Add login-status endpoint**

```python
@auth_bp.route("/<platform>/login-status", methods=["GET"])
def login_status(platform):
    """Poll the current login status for a platform."""
    if platform not in ALL_PLATFORMS:
        return jsonify({"success": False, "error": f"Unknown platform: {platform}"}), 400

    state = _login_service.get_login_status(platform)
    return jsonify({"success": True, **state})
```

- [ ] **Step 4: Add send-sms and verify-sms endpoints**

```python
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
```

- [ ] **Step 5: Add cancel-login endpoint**

```python
@auth_bp.route("/<platform>/cancel-login", methods=["POST"])
def cancel_login(platform):
    """Cancel an in-progress login session."""
    if platform not in ALL_PLATFORMS:
        return jsonify({"success": False, "error": f"Unknown platform: {platform}"}), 400

    result = _login_service.cancel_login(platform)
    return jsonify(result)
```

- [ ] **Step 6: Verify the Flask app starts without errors**

Run:
```bash
cd "d:/文件/IEEE/备份1/BettaFish-main/BettaFish-main"
python -c "from MindSpider.webapp.app import create_app; app = create_app(); print('Routes:', [r.rule for r in app.url_map.iterrules() if 'login' in r.rule or 'sms' in r.rule])"
```
Expected: Shows the new routes including `start-login`, `login-status`, `send-sms`, `verify-sms`, `cancel-login`.

- [ ] **Step 7: Commit**

```bash
git add MindSpider/webapp/api/auth.py
git commit -m "feat: add 5 login API endpoints for platform QR/SMS login"
```

---

### Task 4: Frontend API — Login Functions

**Files:**
- Modify: `MindSpider/frontend/src/api/auth.ts`

Add TypeScript functions for the 5 new login endpoints.

**Context for the implementer:**
- Existing `auth.ts` is at `MindSpider/frontend/src/api/auth.ts` (29 lines)
- Uses `client` from `./client` (axios instance with baseURL)
- Follows existing patterns: async functions returning `res.data`

- [ ] **Step 1: Add login API functions**

Append to `MindSpider/frontend/src/api/auth.ts`:

```ts
export interface LoginState {
  success: boolean
  status: string
  qr_code?: string
  error?: string
  login_id?: string
}

export async function startLogin(platform: string, method: 'qrcode' | 'sms' = 'qrcode') {
  const res = await client.post<LoginState>(`/auth/${platform}/start-login`, { method })
  return res.data
}

export async function getLoginStatus(platform: string) {
  const res = await client.get<LoginState>(`/auth/${platform}/login-status`)
  return res.data
}

export async function sendSms(platform: string, phone: string) {
  const res = await client.post<{ success: boolean }>(`/auth/${platform}/send-sms`, { phone })
  return res.data
}

export async function verifySms(platform: string, code: string) {
  const res = await client.post<{ success: boolean }>(`/auth/${platform}/verify-sms`, { code })
  return res.data
}

export async function cancelLogin(platform: string) {
  const res = await client.post<{ success: boolean }>(`/auth/${platform}/cancel-login`)
  return res.data
}
```

- [ ] **Step 2: Commit**

```bash
git add MindSpider/frontend/src/api/auth.ts
git commit -m "feat: add frontend login API functions for QR/SMS login"
```

---

### Task 5: LoginManager.vue — Full Redesign with Login Dialog

**Files:**
- Modify: `MindSpider/frontend/src/views/LoginManager.vue`

This is the largest task. Redesign the Cookie Management page to add a "登录" button on each platform card and a login dialog with QR code display + SMS form.

**Context for the implementer:**
- Existing `LoginManager.vue` is at `MindSpider/frontend/src/views/LoginManager.vue` (283 lines)
- Uses Element Plus components (el-card, el-button, el-tag, el-dialog, el-input)
- Uses `fetchPlatformStatuses`, `importCookie`, `verifyCookie`, `clearLogin` from `../api/auth`
- The `platformInfo` object maps platform names to labels, colors, and icons
- SMS login is only supported for `douyin` and `xiaohongshu` (other platforms don't have `sms_tab` in the config)

- [ ] **Step 1: Replace the entire `<script setup>` section**

Replace the entire `<script setup lang="ts">` block in `LoginManager.vue` with:

```vue
<script setup lang="ts">
import { ref, onMounted, onUnmounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  fetchPlatformStatuses,
  importCookie as apiImportCookie,
  verifyCookie,
  clearLogin as apiClearLogin,
  startLogin,
  getLoginStatus,
  sendSms,
  verifySms,
  cancelLogin,
  type PlatformStatus,
} from '../api/auth'

interface LocalPlatformStatus {
  platform: string
  logged_in: boolean
  expired: boolean
  last_verified: string | null
  username: string | null
}

const platforms = ref<LocalPlatformStatus[]>([])
const loading = ref(false)
const cookieDialogVisible = ref(false)
const currentPlatform = ref('')
const cookieInput = ref('')

// Login dialog state
const loginDialogVisible = ref(false)
const loginPlatform = ref('')
const loginMethod = ref<'qrcode' | 'sms'>('qrcode')
const loginStatus = ref('none')  // none | launching | qr_ready | sms_form_ready | sms_sent | logged_in | failed
const loginQrCode = ref('')
const loginError = ref('')
const loginPollTimer = ref<ReturnType<typeof setInterval> | null>(null)
const smsPhone = ref('')
const smsCode = ref('')

// Platforms that support SMS login
const SMS_PLATFORMS = ['douyin', 'xiaohongshu']

const platformInfo: Record<string, { label: string; color: string; icon: string }> = {
  bilibili: { label: 'B站', color: '#00a1d6', icon: 'VideoPlay' },
  douyin: { label: '抖音', color: '#161823', icon: 'VideoCamera' },
  kuaishou: { label: '快手', color: '#ff4906', icon: 'Film' },
  xiaohongshu: { label: '小红书', color: '#fe2c55', icon: 'Notebook' },
  weibo: { label: '微博', color: '#e6162d', icon: 'ChatLineSquare' },
  tieba: { label: '贴吧', color: '#4879bd', icon: 'ChatDotSquare' },
  zhihu: { label: '知乎', color: '#0066ff', icon: 'Reading' },
}

const defaultPlatforms: LocalPlatformStatus[] = Object.keys(platformInfo).map((key) => ({
  platform: key,
  logged_in: false,
  expired: false,
  last_verified: null,
  username: null,
}))

function getStatusBadge(platform: LocalPlatformStatus) {
  if (platform.logged_in && !platform.expired) return { label: '已登录', type: 'success' }
  if (platform.expired) return { label: '已过期', type: 'warning' }
  return { label: '未登录', type: 'info' }
}

async function fetchPlatforms() {
  loading.value = true
  try {
    const data = await fetchPlatformStatuses()
    platforms.value = (data.platforms || []).map((p: PlatformStatus) => ({
      platform: p.platform,
      logged_in: p.status === 'active',
      expired: p.status === 'expired',
      last_verified: p.last_verified_at,
      username: null,
    }))
    for (const key of Object.keys(platformInfo)) {
      if (!platforms.value.find((p) => p.platform === key)) {
        platforms.value.push({
          platform: key,
          logged_in: false,
          expired: false,
          last_verified: null,
          username: null,
        })
      }
    }
  } catch {
    platforms.value = [...defaultPlatforms]
  } finally {
    loading.value = false
  }
}

// Cookie import
function openCookieDialog(platform: string) {
  currentPlatform.value = platform
  cookieInput.value = ''
  cookieDialogVisible.value = true
}

async function importCookie() {
  if (!cookieInput.value.trim()) {
    ElMessage.warning('请输入Cookie内容')
    return
  }
  try {
    await apiImportCookie(currentPlatform.value, cookieInput.value, 'manual')
    ElMessage.success('Cookie导入成功')
    cookieDialogVisible.value = false
    await fetchPlatforms()
  } catch {
    ElMessage.error('Cookie导入失败')
  }
}

// Verify / Clear
async function verifyPlatform(platform: string) {
  try {
    await verifyCookie(platform)
    ElMessage.success('验证成功')
    await fetchPlatforms()
  } catch {
    ElMessage.error('验证失败')
  }
}

async function clearLoginInfo(platform: string) {
  try {
    await ElMessageBox.confirm('确定要清除该平台的登录信息吗？', '确认', {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'warning',
    })
    await apiClearLogin(platform)
    ElMessage.success('登录信息已清除')
    await fetchPlatforms()
  } catch {
    // cancelled or error
  }
}

// Login dialog
function openLoginDialog(platform: string) {
  loginPlatform.value = platform
  loginMethod.value = 'qrcode'
  loginStatus.value = 'none'
  loginQrCode.value = ''
  loginError.value = ''
  smsPhone.value = ''
  smsCode.value = ''
  loginDialogVisible.value = true
  startLoginFlow('qrcode')
}

async function startLoginFlow(method: 'qrcode' | 'sms') {
  stopPolling()
  loginMethod.value = method
  loginStatus.value = 'none'
  loginQrCode.value = ''
  loginError.value = ''

  try {
    await startLogin(loginPlatform.value, method)
    loginStatus.value = 'launching'
    startPolling()
  } catch (e: any) {
    loginStatus.value = 'failed'
    loginError.value = e?.response?.data?.error || '启动登录失败'
  }
}

function startPolling() {
  stopPolling()
  loginPollTimer.value = setInterval(async () => {
    try {
      const data = await getLoginStatus(loginPlatform.value)
      loginStatus.value = data.status

      if (data.qr_code && !loginQrCode.value) {
        loginQrCode.value = data.qr_code
      }

      if (data.status === 'logged_in') {
        stopPolling()
        ElMessage.success('登录成功！')
        await fetchPlatforms()
        setTimeout(() => {
          loginDialogVisible.value = false
        }, 1500)
      }

      if (data.status === 'failed') {
        stopPolling()
        loginError.value = data.error || '登录失败'
      }
    } catch {
      // polling error, continue
    }
  }, 2000)
}

function stopPolling() {
  if (loginPollTimer.value) {
    clearInterval(loginPollTimer.value)
    loginPollTimer.value = null
  }
}

async function handleSendSms() {
  if (!smsPhone.value.trim()) {
    ElMessage.warning('请输入手机号')
    return
  }
  try {
    await sendSms(loginPlatform.value, smsPhone.value)
    loginStatus.value = 'sms_sent'
    ElMessage.success('验证码已发送')
    // Start polling for login completion after SMS
    startPolling()
  } catch {
    ElMessage.error('发送验证码失败')
  }
}

async function handleVerifySms() {
  if (!smsCode.value.trim()) {
    ElMessage.warning('请输入验证码')
    return
  }
  try {
    await verifySms(loginPlatform.value, smsCode.value)
    ElMessage.info('验证码已提交，等待确认...')
    // Polling is already running
  } catch {
    ElMessage.error('验证码验证失败')
  }
}

async function refreshQrCode() {
  await startLoginFlow('qrcode')
}

async function handleLoginDialogClose() {
  stopPolling()
  if (loginStatus.value === 'launching' || loginStatus.value === 'qr_ready' ||
      loginStatus.value === 'sms_form_ready' || loginStatus.value === 'sms_sent') {
    try {
      await cancelLogin(loginPlatform.value)
    } catch {
      // ignore
    }
  }
}

function formatDate(dateStr: string | null) {
  if (!dateStr) return '从未验证'
  return new Date(dateStr).toLocaleString('zh-CN')
}

onMounted(() => {
  fetchPlatforms()
})

onUnmounted(() => {
  stopPolling()
})
</script>
```

- [ ] **Step 2: Replace the entire `<template>` section**

Replace the `<template>` with:

```html
<template>
  <div class="login-manager">
    <h2 class="page-title">登录管理</h2>

    <el-row :gutter="20" v-loading="loading">
      <el-col
        v-for="p in platforms"
        :key="p.platform"
        :xs="24"
        :sm="12"
        :md="8"
        :lg="6"
        class="platform-col"
      >
        <el-card shadow="hover" class="platform-card">
          <div class="platform-header">
            <div class="platform-name">
              <el-icon :size="24" :color="platformInfo[p.platform]?.color">
                <component :is="platformInfo[p.platform]?.icon || 'Monitor'" />
              </el-icon>
              <span>{{ platformInfo[p.platform]?.label || p.platform }}</span>
            </div>
            <el-tag
              :type="(getStatusBadge(p).type as any)"
              size="small"
            >
              {{ getStatusBadge(p).label }}
            </el-tag>
          </div>

          <div class="platform-info">
            <div class="info-row">
              <span class="info-label">用户名：</span>
              <span class="info-value">{{ p.username || '未登录' }}</span>
            </div>
            <div class="info-row">
              <span class="info-label">上次验证：</span>
              <span class="info-value">{{ formatDate(p.last_verified) }}</span>
            </div>
          </div>

          <div class="platform-actions">
            <el-button size="small" type="primary" @click="openLoginDialog(p.platform)">
              <el-icon><Connection /></el-icon> 登录
            </el-button>
            <el-button size="small" @click="openCookieDialog(p.platform)">
              <el-icon><Key /></el-icon> 导入
            </el-button>
            <el-button size="small" @click="verifyPlatform(p.platform)">
              <el-icon><CircleCheck /></el-icon> 验证
            </el-button>
            <el-button
              size="small"
              type="danger"
              @click="clearLoginInfo(p.platform)"
              :disabled="!p.logged_in"
            >
              <el-icon><Delete /></el-icon> 清除
            </el-button>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <!-- Cookie import dialog -->
    <el-dialog
      v-model="cookieDialogVisible"
      :title="`导入Cookie - ${platformInfo[currentPlatform]?.label || currentPlatform}`"
      width="500px"
    >
      <el-input
        v-model="cookieInput"
        type="textarea"
        :rows="8"
        placeholder="请粘贴Cookie内容"
      />
      <template #footer>
        <el-button @click="cookieDialogVisible = false">取消</el-button>
        <el-button type="primary" @click="importCookie">确认导入</el-button>
      </template>
    </el-dialog>

    <!-- Login dialog -->
    <el-dialog
      v-model="loginDialogVisible"
      :title="`登录 - ${platformInfo[loginPlatform]?.label || loginPlatform}`"
      width="480px"
      destroy-on-close
      @close="handleLoginDialogClose"
    >
      <el-tabs v-model="loginMethod" @tab-change="(m: any) => startLoginFlow(m)">
        <!-- QR Code Tab -->
        <el-tab-pane label="QR码登录" name="qrcode">
          <div class="qr-section">
            <div v-if="loginStatus === 'launching'" class="qr-loading">
              <el-icon class="is-loading" :size="32"><Loading /></el-icon>
              <p>正在启动浏览器...</p>
            </div>
            <div v-else-if="loginQrCode" class="qr-display">
              <img :src="loginQrCode" alt="QR Code" class="qr-image" />
              <p class="qr-hint">请使用{{ platformInfo[loginPlatform]?.label }}APP扫描二维码登录</p>
            </div>
            <div v-else-if="loginStatus === 'failed'" class="qr-error">
              <el-icon :size="32" color="#f56c6c"><CircleCloseFilled /></el-icon>
              <p>{{ loginError || '登录失败' }}</p>
              <el-button type="primary" size="small" @click="refreshQrCode">重试</el-button>
            </div>
            <div v-else class="qr-loading">
              <p>准备中...</p>
            </div>
          </div>
        </el-tab-pane>

        <!-- SMS Tab (only for douyin + xiaohongshu) -->
        <el-tab-pane
          v-if="SMS_PLATFORMS.includes(loginPlatform)"
          label="手机验证码"
          name="sms"
          :disabled="!SMS_PLATFORMS.includes(loginPlatform)"
        >
          <div class="sms-section">
            <el-form label-width="80px">
              <el-form-item label="手机号">
                <el-input
                  v-model="smsPhone"
                  placeholder="请输入手机号"
                  :disabled="loginStatus === 'sms_sent' || loginStatus === 'logged_in'"
                />
              </el-form-item>
              <el-form-item>
                <el-button
                  type="primary"
                  @click="handleSendSms"
                  :loading="loginStatus === 'launching' || loginStatus === 'sms_form_ready'"
                  :disabled="loginStatus === 'sms_sent' || loginStatus === 'logged_in'"
                >
                  发送验证码
                </el-button>
              </el-form-item>
              <el-form-item v-if="loginStatus === 'sms_sent' || loginStatus === 'logged_in'" label="验证码">
                <el-input
                  v-model="smsCode"
                  placeholder="请输入验证码"
                  :disabled="loginStatus === 'logged_in'"
                />
              </el-form-item>
              <el-form-item v-if="loginStatus === 'sms_sent'">
                <el-button type="primary" @click="handleVerifySms">确认登录</el-button>
              </el-form-item>
            </el-form>
          </div>
        </el-tab-pane>
      </el-tabs>

      <!-- Status bar -->
      <div class="login-status-bar">
        <template v-if="loginStatus === 'logged_in'">
          <el-tag type="success">登录成功</el-tag>
        </template>
        <template v-else-if="loginStatus === 'failed'">
          <el-tag type="danger">{{ loginError || '登录失败' }}</el-tag>
        </template>
        <template v-else-if="loginStatus === 'qr_ready'">
          <el-tag type="warning">等待扫码...</el-tag>
          <el-button size="small" link @click="refreshQrCode">刷新二维码</el-button>
        </template>
        <template v-else-if="loginStatus === 'sms_sent'">
          <el-tag type="warning">等待输入验证码...</el-tag>
        </template>
      </div>
    </el-dialog>
  </div>
</template>
```

- [ ] **Step 3: Replace the entire `<style scoped>` section**

Replace the `<style scoped>` with:

```css
<style scoped>
.login-manager {
  max-width: 1200px;
  margin: 0 auto;
}

.page-title {
  font-size: 22px;
  color: #303133;
  margin-bottom: 20px;
}

.platform-col {
  margin-bottom: 20px;
}

.platform-card :deep(.el-card__body) {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.platform-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.platform-name {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 16px;
  font-weight: 600;
  color: #303133;
}

.platform-info {
  background: #f5f7fa;
  border-radius: 6px;
  padding: 10px;
}

.info-row {
  display: flex;
  justify-content: space-between;
  font-size: 13px;
  line-height: 1.8;
}

.info-label {
  color: #909399;
}

.info-value {
  color: #606266;
}

.platform-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

/* QR Code section */
.qr-section {
  display: flex;
  flex-direction: column;
  align-items: center;
  min-height: 280px;
  justify-content: center;
}

.qr-loading {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  color: #909399;
}

.qr-display {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
}

.qr-image {
  width: 240px;
  height: 240px;
  border: 2px solid #e4e7ed;
  border-radius: 8px;
  object-fit: contain;
}

.qr-hint {
  font-size: 14px;
  color: #606266;
  text-align: center;
}

.qr-error {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  color: #f56c6c;
}

/* SMS section */
.sms-section {
  min-height: 200px;
}

/* Login status bar */
.login-status-bar {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 16px;
  padding-top: 12px;
  border-top: 1px solid #ebeef5;
}
</style>
```

- [ ] **Step 4: Verify frontend builds**

Run:
```bash
cd "d:/文件/IEEE/备份1/BettaFish-main/BettaFish-main/MindSpider/frontend"
npm run build
```
Expected: Build completes without errors.

- [ ] **Step 5: Commit**

```bash
git add MindSpider/frontend/src/views/LoginManager.vue
git commit -m "feat: redesign LoginManager with QR code display and SMS login dialog"
```

---

### Task 6: Crawl Task Integration — Cookie Bridge + Subtask Fix

**Files:**
- Create: `MindSpider/webapp/services/cookie_bridge.py`
- Modify: `MindSpider/webapp/tasks/crawl_subtask.py`

Connect the login system to the crawl pipeline so that saved cookies from the login page are used during crawl tasks.

**Context for the implementer:**
- `crawl_subtask.py` is at `MindSpider/webapp/tasks/crawl_subtask.py` (158 lines)
- Currently, when `login_method == "cookie"`, it checks `CookieManager.verify_status()`
- When `login_method == "qrcode"`, it skips cookie check and goes straight to crawl
- `CrawlEngine` at `MindSpider/webapp/services/crawl_engine.py` wraps `PlatformCrawler`
- `PlatformCrawler` at `MindSpider/DeepSentimentCrawling/platform_crawler.py` handles the actual crawling
- MediaCrawler's browser data dirs at `MindSpider/DeepSentimentCrawling/MediaCrawler/browser_data/{platform}_user_data_dir/` already store persistent login state
- The `platform_sessions` table has cookies as JSON

The fix has two parts:
1. **Cookie bridge**: Copy cookies from `platform_sessions` table into MediaCrawler's cookie login format
2. **Subtask fix**: When starting a crawl, check `platform_sessions` for active cookies first. If found, use cookie login instead of qrcode. If not found, tell the user to login via the Cookie Management page.

- [ ] **Step 1: Create cookie_bridge.py**

Create `MindSpider/webapp/services/cookie_bridge.py`:

```python
"""Bridge between webapp cookie storage and MediaCrawler cookie format.

Reads cookies from platform_sessions table and prepares them for
MediaCrawler's cookie login mode.
"""

from typing import Optional

from .cookie_manager import CookieManager

# Cookie domains for each platform (used by MediaCrawler's login_by_cookies)
COOKIE_DOMAINS = {
    "douyin": ".douyin.com",
    "xiaohongshu": ".xiaohongshu.com",
    "bilibili": ".bilibili.com",
    "weibo": ".weibo.cn",
    "kuaishou": ".kuaishou.com",
    "tieba": ".baidu.com",
    "zhihu": ".zhihu.com",
}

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
```

- [ ] **Step 2: Modify crawl_subtask.py to use cookie bridge**

In `MindSpider/webapp/tasks/crawl_subtask.py`, make these changes:

Add import at the top, after the existing imports:
```python
from ..services.cookie_bridge import has_active_cookies
```

Replace the cookie check block (around lines 52-70). Find this section:

```python
            # Step 2: For cookie login, check if we have active cookies
            # For qrcode login, skip check — MediaCrawler will open browser for user to scan
            if login_method == "cookie":
                cookie_mgr = CookieManager()
                cookie_status = cookie_mgr.verify_status(platform)

                if cookie_status != "active":
                    subtask.status = "login_wait"
                    ...
```

Replace with:

```python
            # Step 2: Check if we have active cookies from the login page
            # Use cookie bridge to check platform_sessions table
            cookies_available = has_active_cookies(platform)

            if not cookies_available:
                # No saved cookies — user needs to login via Cookie Management page
                subtask.status = "login_wait"
                subtask.error_message = "需要登录: 请先在登录管理页面完成登录"
                subtask.completed_at = datetime.now()
                db.session.commit()
                logger.warning(f"Subtask {task_id}/{platform}: login required (no active cookies)")
                _update_parent_progress(task_id)
                return {
                    "task_id": task_id,
                    "platform": platform,
                    "status": "login_wait",
                    "error": "需要登录: 请先在登录管理页面完成登录",
                }
```

This change removes the `login_method` distinction entirely. Both QR and cookie login methods now require the user to first login via the Cookie Management page. This is the simpler v1 approach recommended in the spec.

Also update the login_method variable usage. Find:
```python
            logger.info(
                f"Subtask {task_id}/{platform}: starting crawl "
                f"(login={login_method}, {len(keywords)} keywords, max_notes={max_notes})"
            )
```

Change `login_method` to `"cookie"` since we always use cookie login now:

```python
            logger.info(
                f"Subtask {task_id}/{platform}: starting crawl "
                f"(login=cookie, {len(keywords)} keywords, max_notes={max_notes})"
            )
```

And in the CrawlEngine call, change `login_type` to `"cookie"`:

Find:
```python
            result = engine.crawl_platform(
                platform=platform,
                keywords=keywords,
                login_type=login_method,
                max_notes=max_notes,
            )
```

Replace with:

```python
            result = engine.crawl_platform(
                platform=platform,
                keywords=keywords,
                login_type="cookie",
                max_notes=max_notes,
            )
```

- [ ] **Step 3: Remove the CookieManager import that's no longer needed**

In `crawl_subtask.py`, remove the line:
```python
    from ..services.cookie_manager import CookieManager
```

It is no longer used since we replaced the cookie check with `has_active_cookies`.

- [ ] **Step 4: Verify the modified subtask imports correctly**

Run:
```bash
cd "d:/文件/IEEE/备份1/BettaFish-main/BettaFish-main"
python -c "from MindSpider.webapp.services.cookie_bridge import has_active_cookies; print('OK')"
```
Expected: prints "OK"

- [ ] **Step 5: Commit**

```bash
git add MindSpider/webapp/services/cookie_bridge.py MindSpider/webapp/tasks/crawl_subtask.py
git commit -m "feat: add cookie bridge and fix crawl tasks to use saved login cookies"
```

---

### Task 7: Build and Integration Test

**Files:**
- No new files — verify the full system works end-to-end.

- [ ] **Step 1: Build the frontend**

Run:
```bash
cd "d:/文件/IEEE/备份1/BettaFish-main/BettaFish-main/MindSpider/frontend"
npm run build
```
Expected: Build completes without errors. Output is in `webapp/static/`.

- [ ] **Step 2: Start the Flask server and verify API**

Run:
```bash
cd "d:/文件/IEEE/备份1/BettaFish-main/BettaFish-main"
python -c "from MindSpider.webapp.app import create_app; app = create_app(); print('App created OK')"
```
Expected: prints "App created OK"

- [ ] **Step 3: Verify the login worker can launch**

Run:
```bash
cd "d:/文件/IEEE/备份1/BettaFish-main/BettaFish-main"
python MindSpider/webapp/services/login_worker.py --platform douyin --method qrcode --state-file /tmp/test_state.json --cmd-file /tmp/test_cmd.json &
sleep 10
cat /tmp/test_state.json
kill %1
```
Expected: The state file shows `{"status": "qr_ready", "qr_code": "data:image/png;base64,..."}` or `{"status": "launching"}` depending on timing. A Chrome browser window should have appeared briefly.

- [ ] **Step 4: Commit any remaining fixes**

If there are any import fixes or minor issues discovered during testing:

```bash
git add -u
git commit -m "fix: integration fixes for platform login system"
```
