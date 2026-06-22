#!/usr/bin/env python3
"""
LoginWorker -- standalone subprocess for platform login via Playwright.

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


# --- Login State Check ---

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


# --- QR Code Extraction ---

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


# --- QR Code Login Flow ---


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


# --- SMS Login Flow ---

async def wait_for_command(cmd_file: str, expected_action: str, timeout: int = 120) -> Optional[dict]:
    """Wait for a specific command in the command file."""
    for _ in range(timeout):
        cmd = read_cmd(cmd_file)
        if cmd and cmd.get("action") == expected_action:
            return cmd
        await asyncio.sleep(1)
    return None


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


# --- Main Entry Point ---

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

    # Browser data dir -- reuse MediaCrawler's browser_data for cookie sharing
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
