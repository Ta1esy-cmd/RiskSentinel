#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
DeepSentimentCrawling模块 - 平台爬虫管理器
负责配置和调用MediaCrawler进行多平台爬取
"""

import os
import shutil
import subprocess
import sys
import threading
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Optional
import json
from loguru import logger

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.append(str(project_root))

try:
    import config
except ImportError:
    raise ImportError("无法导入config.py配置文件")

# MediaCrawler中需要软链接的目录和文件（不含config，config会单独复制）
_SYMLINK_DIRS = [
    "api", "base", "browser_data", "cache", "cmd_arg", "constant",
    "database", "libs", "media_platform", "model", "proxy", "store",
    "tools",
]
_SYMLINK_FILES = [
    "main.py", "recv_sms.py", "pyproject.toml", "var.py",
]


def _make_link(src: Path, dst: Path, is_dir: bool = False):
    """Create a symlink or junction (Windows) / symlink (Unix)."""
    if dst.exists() or dst.is_symlink():
        return
    try:
        os.symlink(str(src), str(dst), target_is_directory=is_dir)
    except OSError:
        # Windows without admin: use junction for dirs, copy for files
        if is_dir:
            subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(dst), str(src)],
                capture_output=True, check=False,
            )
        else:
            shutil.copy2(str(src), str(dst))


def _is_junction(path: Path) -> bool:
    """Check if a directory is a Windows junction point."""
    if not path.is_dir():
        return False
    try:
        return bool(os.readlink(str(path)))
    except OSError:
        return False


def _safe_remove_workdir(workdir: Path):
    """Remove workdir, unlinking junctions first to avoid deleting shared target data."""
    if not workdir.exists():
        return
    for child in list(workdir.iterdir()):
        try:
            if child.is_symlink():
                child.rmdir() if child.is_dir() else child.unlink()
            elif child.is_dir() and _is_junction(child):
                child.rmdir()
        except OSError:
            pass
    shutil.rmtree(workdir, ignore_errors=True)


class PlatformCrawler:
    """平台爬虫管理器"""

    def __init__(self):
        self.mediacrawler_path = Path(__file__).parent / "MediaCrawler"
        self.supported_platforms = ['xhs', 'dy', 'ks', 'bili', 'wb', 'tieba', 'zhihu']
        self.crawl_stats = {}

        db_config_path = self.mediacrawler_path / "config" / "db_config.py"
        if not self.mediacrawler_path.exists() or not db_config_path.exists():
            raise FileNotFoundError("MediaCrawler子模块未初始化，请先运行: git submodule update --init --recursive")

        logger.info(f"初始化平台爬虫管理器，MediaCrawler路径: {self.mediacrawler_path}")

    @staticmethod
    def _esc(v) -> str:
        """Escape value for safe embedding in double-quoted Python source."""
        return str(v).replace('\\', '\\\\').replace('"', '\\"')

    def _generate_db_config_content(self) -> str:
        """生成db_config.py内容（连接MindSpider数据库）"""
        s = config.settings
        db_dialect = (s.DB_DIALECT or "mysql").lower()
        is_postgresql = db_dialect in ("postgresql", "postgres")
        _e = self._esc
        pg_password = _e(s.DB_PASSWORD if is_postgresql else "bettafish")
        pg_user = _e(s.DB_USER if is_postgresql else "bettafish")
        pg_host = _e(s.DB_HOST if is_postgresql else "127.0.0.1")
        pg_port = s.DB_PORT if is_postgresql else 5444
        pg_db_name = _e(s.DB_NAME if is_postgresql else "bettafish")

        return f'''import os

MYSQL_DB_PWD = "{_e(s.DB_PASSWORD)}"
MYSQL_DB_USER = "{_e(s.DB_USER)}"
MYSQL_DB_HOST = "{_e(s.DB_HOST)}"
MYSQL_DB_PORT = {s.DB_PORT}
MYSQL_DB_NAME = "{_e(s.DB_NAME)}"

mysql_db_config = {{
    "user": MYSQL_DB_USER,
    "password": MYSQL_DB_PWD,
    "host": MYSQL_DB_HOST,
    "port": MYSQL_DB_PORT,
    "db_name": MYSQL_DB_NAME,
}}

REDIS_DB_HOST = "127.0.0.1"
REDIS_DB_PWD = os.getenv("REDIS_DB_PWD", "123456")
REDIS_DB_PORT = os.getenv("REDIS_DB_PORT", 6379)
REDIS_DB_NUM = os.getenv("REDIS_DB_NUM", 0)

CACHE_TYPE_REDIS = "redis"
CACHE_TYPE_MEMORY = "memory"

SQLITE_DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "database", "sqlite_tables.db")
sqlite_db_config = {{"db_path": SQLITE_DB_PATH}}

MONGODB_HOST = os.getenv("MONGODB_HOST", "localhost")
MONGODB_PORT = os.getenv("MONGODB_PORT", 27017)
MONGODB_USER = os.getenv("MONGODB_USER", "")
MONGODB_PWD = os.getenv("MONGODB_PWD", "")
MONGODB_DB_NAME = os.getenv("MONGODB_DB_NAME", "media_crawler")
mongodb_config = {{"host": MONGODB_HOST, "port": int(MONGODB_PORT), "user": MONGODB_USER, "password": MONGODB_PWD, "db_name": MONGODB_DB_NAME}}

POSTGRES_DB_PWD = os.getenv("POSTGRES_DB_PWD", "{pg_password}")
POSTGRES_DB_USER = os.getenv("POSTGRES_DB_USER", "{pg_user}")
POSTGRES_DB_HOST = os.getenv("POSTGRES_DB_HOST", "{pg_host}")
POSTGRES_DB_PORT = os.getenv("POSTGRES_DB_PORT", "{pg_port}")
POSTGRES_DB_NAME = os.getenv("POSTGRES_DB_NAME", "{pg_db_name}")
postgres_db_config = {{"user": POSTGRES_DB_USER, "password": POSTGRES_DB_PWD, "host": POSTGRES_DB_HOST, "port": POSTGRES_DB_PORT, "db_name": POSTGRES_DB_NAME}}
'''

    def _generate_base_config_content(self, platform: str, keywords: List[str],
                                       crawler_type: str = "search", max_notes: int = 50,
                                       headless: bool = True, cookie_string: str = "") -> str:
        """生成base_config.py内容（带优化参数）"""
        db_dialect = (config.settings.DB_DIALECT or "mysql").lower()
        save_data_option = "postgres" if db_dialect in ("postgresql", "postgres") else "db"
        keywords_str = self._esc(",".join(keywords))
        escaped_cookies = cookie_string.replace('\\', '\\\\').replace('"', '\\"')

        # 读取原始config作为模板
        src = self.mediacrawler_path / "config" / "base_config.py"
        with open(src, 'r', encoding='utf-8') as f:
            lines = f.read().split('\n')

        skip_until_paren = False
        new_lines = []
        for line in lines:
            if skip_until_paren:
                if line.strip() == ')':
                    skip_until_paren = False
                continue

            replaced = None
            if line.startswith('PLATFORM = '):
                replaced = f'PLATFORM = "{platform}"'
            elif line.startswith('KEYWORDS = '):
                replaced = f'KEYWORDS = "{keywords_str}"'
            elif line.startswith('CRAWLER_TYPE = '):
                replaced = f'CRAWLER_TYPE = "{crawler_type}"'
            elif line.startswith('SAVE_DATA_OPTION = '):
                replaced = f'SAVE_DATA_OPTION = "{save_data_option}"'
            elif line.startswith('CRAWLER_MAX_NOTES_COUNT = '):
                replaced = f'CRAWLER_MAX_NOTES_COUNT = {max_notes}'
            elif line.startswith('ENABLE_GET_COMMENTS = '):
                replaced = 'ENABLE_GET_COMMENTS = True'
            elif line.startswith('CRAWLER_MAX_COMMENTS_COUNT_SINGLENOTES = '):
                replaced = 'CRAWLER_MAX_COMMENTS_COUNT_SINGLENOTES = 10'
            elif line.startswith('HEADLESS = '):
                replaced = f'HEADLESS = {headless}'
            elif line.startswith('COOKIES = '):
                replaced = f'COOKIES = "{escaped_cookies}"'
            elif line.startswith('MAX_CONCURRENCY_NUM = '):
                replaced = 'MAX_CONCURRENCY_NUM = 6'
            elif line.startswith('CRAWLER_MAX_SLEEP_SEC = '):
                replaced = 'CRAWLER_MAX_SLEEP_SEC = 0.3'

            if replaced is not None:
                new_lines.append(replaced)
                if line.rstrip().endswith('('):
                    skip_until_paren = True
            else:
                new_lines.append(line)

        return '\n'.join(new_lines)

    def _prepare_workdir(self, platform: str, keywords: List[str],
                          crawler_type: str = "search", max_notes: int = 50,
                          headless: bool = True, cookie_string: str = "") -> Path:
        """创建平台隔离的临时工作目录。

        复制config目录，软链接其他目录和文件。每个平台互不干扰。
        """
        workdir = self.mediacrawler_path / "tmp" / f"crawl_{platform}"
        if workdir.exists():
            _safe_remove_workdir(workdir)
        workdir.mkdir(parents=True, exist_ok=True)

        # Link directories
        for d in _SYMLINK_DIRS:
            src = self.mediacrawler_path / d
            dst = workdir / d
            if src.exists():
                _make_link(src, dst, is_dir=True)

        # Link files
        for f in _SYMLINK_FILES:
            src = self.mediacrawler_path / f
            dst = workdir / f
            if src.exists():
                _make_link(src, dst, is_dir=False)

        # 复制并写入config
        config_src = self.mediacrawler_path / "config"
        config_dst = workdir / "config"
        if config_dst.exists() or config_dst.is_symlink():
            # 如果是之前的symlink，先删除
            if config_dst.is_symlink():
                config_dst.unlink()
            else:
                shutil.rmtree(config_dst)
        shutil.copytree(str(config_src), str(config_dst))

        # 写入db_config.py
        with open(config_dst / "db_config.py", 'w', encoding='utf-8') as f:
            f.write(self._generate_db_config_content())

        # 写入base_config.py
        with open(config_dst / "base_config.py", 'w', encoding='utf-8') as f:
            f.write(self._generate_base_config_content(
                platform, keywords, crawler_type, max_notes, headless, cookie_string
            ))

        # 复制platform-specific config (e.g. bilibili_config.py)
        for cfg_file in config_src.iterdir():
            if cfg_file.name.endswith("_config.py") and cfg_file.name != "db_config.py" and cfg_file.name != "base_config.py":
                dst_file = config_dst / cfg_file.name
                if not dst_file.exists():
                    shutil.copy2(str(cfg_file), str(dst_file))

        logger.info(f"Prepared isolated workdir for {platform}: {workdir}")
        return workdir

    def _cleanup_workdir(self, platform: str):
        """清理临时工作目录"""
        workdir = self.mediacrawler_path / "tmp" / f"crawl_{platform}"
        if workdir.exists():
            _safe_remove_workdir(workdir)
            logger.info(f"Cleaned up workdir for {platform}")

    def run_crawler(self, platform: str, keywords: List[str],
                   login_type: str = "qrcode", max_notes: int = 50,
                   cookie_string: str = "") -> Dict:
        """运行爬虫（使用隔离工作目录，支持多平台并行）"""
        if platform not in self.supported_platforms:
            raise ValueError(f"不支持的平台: {platform}")
        if not keywords:
            raise ValueError("关键词列表不能为空")

        logger.info(f"\n开始爬取平台: {platform}, 关键词: {len(keywords)}个, max_notes={max_notes}")
        start_time = datetime.now()
        workdir = None

        try:
            show_browser = login_type in ("qrcode", "phone")
            workdir = self._prepare_workdir(
                platform, keywords, "search", max_notes,
                headless=not show_browser, cookie_string=cookie_string,
            )

            db_dialect = (config.settings.DB_DIALECT or "mysql").lower()
            save_data_option = "postgres" if db_dialect in ("postgresql", "postgres") else "db"
            headless_flag = "false" if show_browser else "true"

            cmd = [
                sys.executable, "main.py",
                "--platform", platform,
                "--lt", login_type,
                "--type", "search",
                "--save_data_option", save_data_option,
                "--headless", headless_flag,
            ]
            if cookie_string:
                cmd.extend(["--cookies", cookie_string])

            logger.info(f"[{platform}] cmd: {' '.join(cmd)}")
            logger.info(f"[{platform}] cwd: {workdir}")

            result = subprocess.run(
                cmd,
                cwd=str(workdir),
                timeout=3600,
                capture_output=True,
                encoding='utf-8',
                errors='replace',
            )

            duration = (datetime.now() - start_time).total_seconds()
            # DEBUG: dump full stderr to file
            debug_path = self.mediacrawler_path / "tmp" / f"debug_{platform}.log"
            debug_path.parent.mkdir(parents=True, exist_ok=True)
            with open(debug_path, 'w', encoding='utf-8') as df:
                df.write("=== STDOUT ===\n")
                df.write(result.stdout or "")
                df.write("\n=== STDERR ===\n")
                df.write(result.stderr or "")
            logger.info(f"[{platform}] Full output saved to {debug_path}")
            notes_count = 0
            comments_count = 0
            errors_count = 0
            combined_output = (result.stdout or "") + (result.stderr or "")
            for line in combined_output.splitlines():
                if ("aweme id:" in line or "note id:" in line or "video id:" in line
                        or "zhihu content:" in line or "tieba note:" in line):
                    notes_count += 1
                if ("aweme comment:" in line or "note comment:" in line or "video comment:" in line
                        or "zhihu content comment:" in line or "tieba comment:" in line):
                    comments_count += 1
                if "ERROR" in line:
                    errors_count += 1

            crawl_stats = {
                "platform": platform,
                "keywords_count": len(keywords),
                "duration_seconds": duration,
                "start_time": start_time.isoformat(),
                "end_time": datetime.now().isoformat(),
                "return_code": result.returncode,
                "success": result.returncode == 0,
                "notes_count": notes_count,
                "comments_count": comments_count,
                "errors_count": errors_count,
            }
            self.crawl_stats[platform] = crawl_stats

            if result.returncode == 0:
                logger.info(f"[{platform}] completed in {duration:.0f}s, {notes_count} items")
            else:
                stderr_tail = (result.stderr or "")[-5000:]
                # 把可读的错误原因透传到返回值，避免上层只看到「未知错误」。
                crawl_stats["error"] = self._extract_error(result.stderr or "", result.returncode)
                crawl_stats["stderr_tail"] = (result.stderr or "")[-2000:]
                logger.error(f"[{platform}] failed (rc={result.returncode}), {duration:.0f}s\nstderr(tail): {stderr_tail}")

            return crawl_stats

        except subprocess.TimeoutExpired:
            logger.error(f"[{platform}] timeout after 3600s")
            return {"success": False, "error": "爬取超时", "platform": platform}
        except Exception as e:
            logger.exception(f"[{platform}] exception: {e}")
            return {"success": False, "error": str(e), "platform": platform}
        finally:
            if workdir:
                self._cleanup_workdir(platform)

    @staticmethod
    def _extract_error(stderr: str, return_code: int) -> str:
        """从子进程 stderr 提取一行可读的错误原因。

        优先返回明确的 ``XxxError: ...`` 行（如 ModuleNotFoundError），
        其次返回最后一个非空行；都没有时给出含退出码的兜底文案。
        """
        lines = [ln.strip() for ln in (stderr or "").splitlines() if ln.strip()]
        for ln in reversed(lines):
            if "Error" in ln or "error" in ln.lower():
                return ln
        if lines:
            return lines[-1]
        return f"子进程异常退出(code={return_code})，无 stderr 输出"

    def get_crawl_statistics(self) -> Dict:
        return {
            "platforms_crawled": list(self.crawl_stats.keys()),
            "total_platforms": len(self.crawl_stats),
            "detailed_stats": self.crawl_stats,
        }
