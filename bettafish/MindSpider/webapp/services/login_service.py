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
        self.cleanup_stale_files()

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
        proc = self._active_logins.get(platform)

        if not os.path.exists(state_file):
            # No state file — check if process is still running or died
            if proc and proc.poll() is None:
                return {"status": "launching"}
            if proc and proc.poll() is not None:
                # Worker exited without writing state — it crashed
                self._cleanup_process(platform)
                return {"status": "failed", "error": "登录进程异常退出，请确认Chrome浏览器已安装"}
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
