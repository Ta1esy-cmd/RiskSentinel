# Platform Login System Design Spec

## Overview

Add proactive platform login to the Cookie Management page and fix the broken QR login during crawl tasks.

**Current problem**: Users must wait for a crawl task to trigger login. When they create a crawl task with QR login, no Chrome browser window appears (Celery worker runs headless). The Cookie Management page only supports manual cookie paste.

**Solution**: Create a LoginWorker subprocess that launches a real Chrome browser via Playwright, extracts the QR code image, returns it to the web UI, and polls for login completion. The same worker supports SMS verification code login. After login, cookies are saved to both the `platform_sessions` table (for webapp) and MediaCrawler's `browser_data/` directory (for crawl tasks).

---

## Architecture

```
Frontend (LoginManager.vue)
  → Click "登录" → Login dialog (QR tab + SMS tab)
  → Polls GET /auth/<platform>/login-status
  → On success: updates card status

Flask Auth API
  POST /auth/<platform>/start-login       → starts LoginWorker subprocess
  GET  /auth/<platform>/login-status      → reads state file
  POST /auth/<platform>/send-sms          → writes command to cmd file
  POST /auth/<platform>/verify-sms        → writes command to cmd file
  POST /auth/<platform>/cancel-login      → kills subprocess

LoginWorker (subprocess, login_worker.py)
  Playwright → Chrome (non-headless, persistent browser_data/)
  → Navigate to platform login page
  → Extract QR code → write to state JSON
  → Poll for login state change
  → On success: extract cookies → write to state JSON + save to DB

Crawl Task Integration (crawl_subtask.py)
  → Before crawl: check platform_sessions for active cookies
  → If found: inject cookies into MediaCrawler's browser context
  → If not found: mark subtask as login_wait
```

**IPC mechanism**: JSON files in temp directory.
- `{login_id}_state.json`: Worker writes status updates, QR code, cookies
- `{login_id}_cmd.json`: Flask writes phone numbers, SMS codes

---

## Backend: LoginWorker

**File**: `MindSpider/webapp/services/login_worker.py`

A standalone Python script that runs as a subprocess. Accepts platform + method as CLI args, communicates via JSON files.

### Platform Config

A dictionary mapping each platform to its login-specific selectors and URLs:

```python
PLATFORM_CONFIG = {
    "douyin": {
        "login_url": "https://www.douyin.com",
        "qr_selector": "xpath=//div[@id='animate_qrcode_container']//img",
        "sms_tab_selector": "xpath=//li[text()='验证码登录']",
        "sms_form_selector": "xpath=//article[@class='web-login-mobile-code']",
        "phone_input_selector": "xpath=//input[@placeholder='手机号']",
        "send_code_selector": "xpath=//span[text()='获取验证码']",
        "code_input_selector": "xpath=//input[@placeholder='请输入验证码']",
        "submit_selector": "xpath=//button[@class='web-login-button']",
        "login_check": "douyin",  # key for login check function
        "user_data_dir": "dy_user_data_dir",
    },
    "xiaohongshu": {
        "login_url": "https://www.xiaohongshu.com",
        "qr_selector": "xpath=//img[@class='qrcode-img']",
        "login_button_selector": "xpath=//*[@id='app']/div[1]/div[2]/div[1]/ul/div[1]/button",
        "sms_tab_selector": 'xpath=//div[@class="login-container"]//div[@class="other-method"]/div[1]',
        "phone_input_selector": "label.phone > input",
        "send_code_selector": "label.auth-code > span",
        "code_input_selector": "label.auth-code > input",
        "submit_selector": "div.input-container > button",
        "agree_selector": "xpath=//div[@class='agreements']//*[local-name()='svg']",
        "login_check": "xhs",
        "user_data_dir": "xhs_user_data_dir",
    },
    # bilibili, weibo, kuaishou, tieba, zhihu — similar configs
}
```

### Login Check Functions

Each platform has a different way to detect successful login:

| Platform | Detection Method |
|----------|-----------------|
| douyin | `localStorage.HasUserLogin == "1"` or cookie `LOGIN_STATUS == "1"` |
| xiaohongshu | Element `//a[contains(@href, '/user/profile/')]//span[text()='我']` visible, or `web_session` cookie changed |
| bilibili | Cookie `SESSDATA` present and non-empty |
| weibo | Cookie `SUB` present |
| kuaishou | Cookie `userId` present |
| tieba | Cookie `BDUSS` present (Baidu account) |
| zhihu | Cookie `z_c0` present |

### State File Protocol

**State file** (`{login_id}_state.json`):

```json
// Phase 1: Browser launching
{"status": "launching"}

// Phase 2: QR code extracted
{"status": "qr_ready", "qr_code": "data:image/png;base64,..."}

// Phase 2b: SMS form ready
{"status": "sms_form_ready"}

// Phase 3: SMS code sent
{"status": "sms_sent"}

// Phase 4: Login success
{"status": "logged_in", "cookies": {"name": "value", ...}}

// Error
{"status": "failed", "error": "QR code element not found"}
```

**Command file** (`{login_id}_cmd.json`):

Flask writes commands that the worker reads:

```json
// Send SMS to this phone
{"action": "send_sms", "phone": "13800138000"}

// Submit SMS verification code
{"action": "verify_sms", "code": "123456"}

// Cancel login
{"action": "cancel"}
```

### LoginWorker Flow

**QR Code Login:**
1. Launch Chrome with Playwright (non-headless, persistent `browser_data/`)
2. Navigate to `{login_url}`
3. Wait for page load (10s timeout)
4. Find QR code element via `qr_selector`
5. Extract base64 image from element's `src` attribute (or screenshot the element)
6. Write `{"status": "qr_ready", "qr_code": "..."}` to state file
7. Poll login state every 1 second (max 600 attempts = 10 minutes)
8. On success: extract all cookies from browser context
9. Write `{"status": "logged_in", "cookies": {...}}` to state file
10. Browser data persists in `browser_data/{platform}_user_data_dir/`

**SMS Verification Login:**
1. Same browser launch and navigation as QR
2. Click SMS tab (`sms_tab_selector`)
3. Write `{"status": "sms_form_ready"}` to state file
4. Wait for command file to contain `send_sms` action
5. Read phone number, fill phone input, click send code button
6. Handle potential slider verification (if appears, log warning — user may need to manually handle)
7. Write `{"status": "sms_sent"}` to state file
8. Wait for command file to contain `verify_sms` action
9. Read code, fill code input, click submit
10. Poll login state (same as QR)
11. On success: extract cookies, write to state file

### Cookie Extraction

After login success:
1. `cookies = await browser_context.cookies()`
2. Convert to dict: `{cookie['name']: cookie['value'] for cookie in cookies}`
3. Write to state file
4. Also save to `platform_sessions` table via a direct DB write (the worker can import the Flask app context)

### Browser Management

- Uses Playwright's `launch_persistent_context()` with `browser_data/{platform}_user_data_dir/`
- `headless=False` so the user can see the browser and handle any manual verification
- Browser data directory is shared with MediaCrawler (same path convention)
- On login completion, browser stays open for 5 seconds then closes

---

## Backend: LoginService

**File**: `MindSpider/webapp/services/login_service.py`

Manages LoginWorker subprocesses. One active login per platform at a time.

```python
class LoginService:
    """Manages platform login via LoginWorker subprocesses."""

    def start_login(self, platform: str, method: str = "qrcode") -> dict:
        """Start a login worker for the given platform.
        Returns {login_id, status}."""

    def get_login_status(self, platform: str) -> dict:
        """Read the state file for the platform's active login.
        Returns {status, qr_code?, error?}."""

    def send_sms(self, platform: str, phone: str) -> dict:
        """Write send_sms command to the platform's cmd file."""

    def verify_sms(self, platform: str, code: str) -> dict:
        """Write verify_sms command to the platform's cmd file."""

    def cancel_login(self, platform: str) -> dict:
        """Kill the login worker subprocess."""

    def _save_cookies_to_db(self, platform: str, cookies: dict):
        """Save extracted cookies to platform_sessions table."""
```

**Subprocess tracking**: `_active_logins: dict[str, subprocess.Popen]` maps platform → running subprocess.

**Login ID**: `{platform}_{timestamp}` (e.g., `douyin_1713342000`). Used as prefix for state/cmd files.

**Cleanup**: State and command files are deleted after login completes or is cancelled. Stale files (older than 30 minutes) are cleaned up on startup.

---

## Backend: API Endpoints

Added to `MindSpider/webapp/api/auth.py`:

### `POST /auth/<platform>/start-login`

Start a login session for a platform.

**Request body:**
```json
{"method": "qrcode"}   // or "sms"
```

**Response (QR):**
```json
{
  "success": true,
  "login_id": "douyin_1713342000",
  "status": "launching"
}
```

Then the frontend polls `login-status` until `qr_ready`, then displays the QR code.

### `GET /auth/<platform>/login-status`

Poll the current login status.

**Response:**
```json
{
  "success": true,
  "status": "qr_ready",
  "qr_code": "data:image/png;base64,..."
}
```

Status values: `launching` | `qr_ready` | `sms_form_ready` | `sms_sent` | `logged_in` | `failed`

### `POST /auth/<platform>/send-sms`

Send SMS verification code.

**Request body:**
```json
{"phone": "13800138000"}
```

### `POST /auth/<platform>/verify-sms`

Submit SMS verification code.

**Request body:**
```json
{"code": "123456"}
```

### `POST /auth/<platform>/cancel-login`

Cancel an in-progress login session.

---

## Frontend: LoginManager.vue Redesign

### UI Structure

Replace the existing cookie-import-only design with:

**Each platform card** gets a prominent "登录" button (blue, primary) alongside the existing "导入Cookie", "验证", "清除" buttons.

**Login dialog** (triggered by "登录" button):

```
┌─────────────────────────────────────────┐
│  登录 - 抖音                      [×]   │
├─────────────────────────────────────────┤
│  ┌──────────┐ ┌──────────┐             │
│  │ QR码登录 │ │ 手机验证码 │  ← tabs   │
│  └──────────┘ └──────────┘             │
│                                         │
│  [QR Tab]                               │
│  ┌─────────────────────────────┐       │
│  │                             │       │
│  │      [QR Code Image]        │       │
│  │                             │       │
│  └─────────────────────────────┘       │
│  请使用抖音APP扫描二维码登录            │
│  状态: 等待扫码...  [刷新] [取消]       │
│                                         │
│  [SMS Tab]                              │
│  手机号: [___________] [发送验证码]     │
│  验证码: [______] [确认登录]            │
│  状态: 等待输入...  [取消]              │
└─────────────────────────────────────────┘
```

### QR Code Tab Behavior

1. On tab activation: POST `/auth/<platform>/start-login` with `method: "qrcode"`
2. Start polling GET `/auth/<platform>/login-status` every 2 seconds
3. When `status === "qr_ready"`: display the `qr_code` base64 as an `<img>` src
4. Continue polling — when `status === "logged_in"`:
   - Show success message
   - Update platform card status to "已登录"
   - Close dialog after 2 seconds
5. When `status === "failed"`: show error message, offer retry
6. "刷新" button: cancel current login, start new one
7. On dialog close: POST `/auth/<platform>/cancel-login` if login is still in progress

### SMS Tab Behavior

1. On tab activation: POST `/auth/<platform>/start-login` with `method: "sms"`
2. Poll until `status === "sms_form_ready"`
3. Show phone input field
4. User enters phone, clicks "发送验证码"
5. POST `/auth/<platform>/send-sms` with phone number
6. Poll until `status === "sms_sent"`
7. Show code input field
8. User enters code, clicks "确认登录"
9. POST `/auth/<platform>/verify-sms` with code
10. Poll until `status === "logged_in"` → show success

### Platform Card Changes

- "登录" button: Blue primary, always visible
- "导入Cookie" button: Keep for manual fallback
- Status badge: Shows "已登录" / "未登录" / "登录中..."
- If login is in progress: badge shows "登录中..." with spinning indicator

---

## Crawl Task Integration

### Fix 1: Use Saved Cookies During Crawl

**File**: `MindSpider/webapp/tasks/crawl_subtask.py`

When `login_method == "cookie"`:
1. Check `platform_sessions` table for active cookies
2. If found: write cookies to a temp file and pass to PlatformCrawler
3. PlatformCrawler uses cookie login mode (`login_by_cookies`) instead of QR code
4. If not found: mark subtask as `login_wait` (existing behavior)

### Fix 2: Support QR Login From Crawl Task

When `login_method == "qrcode"`:
1. The Celery worker can't show a browser (headless environment)
2. **New approach**: Instead of launching browser directly, the crawl task triggers the same LoginWorker mechanism
3. The subtask status is set to `login_wait` with a special `login_url` field
4. The frontend shows a "登录" button that opens the login dialog
5. After login completes, the subtask automatically resumes

**Simpler alternative** (recommended for v1): 
- QR login during crawl tasks requires the user to first login via Cookie Management page
- The crawl task only supports cookie login (using saved cookies from platform_sessions)
- The task creation form changes the "QR码登录" option to show a message: "请先在登录管理页面完成登录"

### Fix 3: Cookie File Bridge

**File**: `MindSpider/webapp/services/cookie_bridge.py`

A utility that:
1. Reads cookies from `platform_sessions` table
2. Writes them to a cookie file format that MediaCrawler can consume
3. Or injects them directly into the browser_data directory

This bridges the gap between the webapp's cookie storage and MediaCrawler's browser-based cookie storage.

---

## Platform Login URLs

| Platform | Login URL | Notes |
|----------|-----------|-------|
| douyin | `https://www.douyin.com` | Auto-popup login dialog |
| xiaohongshu | `https://www.xiaohongshu.com` | Login button in top nav |
| bilibili | `https://passport.bilibili.com/login` | Direct login page |
| weibo | `https://weibo.com` | Redirects to login |
| kuaishou | `https://www.kuaishou.com` | Login in top nav |
| tieba | `https://tieba.baidu.com` | Uses Baidu account |
| zhihu | `https://www.zhihu.com/signin` | Direct login page |

---

## File Structure

| File | Action | Description |
|------|--------|-------------|
| `MindSpider/webapp/services/login_worker.py` | **Create** | Subprocess script: Playwright browser automation |
| `MindSpider/webapp/services/login_service.py` | **Create** | Flask integration: manages worker subprocesses |
| `MindSpider/webapp/services/cookie_bridge.py` | **Create** | Cookie format bridge between webapp and MediaCrawler |
| `MindSpider/webapp/api/auth.py` | **Modify** | Add 5 new login endpoints |
| `MindSpider/webapp/tasks/crawl_subtask.py` | **Modify** | Use saved cookies for crawl tasks |
| `MindSpider/frontend/src/views/LoginManager.vue` | **Modify** | Full redesign with login dialog |
| `MindSpider/frontend/src/api/auth.ts` | **Modify** | Add login API functions |

---

## Out of Scope (v1)

- Automatic cookie refresh/rotation
- Slider verification handling in the worker (user handles manually in visible browser)
- Multiple simultaneous platform logins (one at a time)
- Account switching (single account per platform)
- Cookie expiration detection (beyond stored status)
