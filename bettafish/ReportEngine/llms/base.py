"""
Report Engine 默认的OpenAI兼容LLM客户端封装。

提供统一的非流式/流式调用、可选重试、字节安全拼接与模型元信息查询。
"""

import os
import sys
from typing import Any, Dict, Optional, Generator
from loguru import logger

from openai import OpenAI

current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(os.path.dirname(current_dir))
utils_dir = os.path.join(project_root, "utils")
if utils_dir not in sys.path:
    sys.path.append(utils_dir)

try:
    from retry_helper import with_retry, LLM_RETRY_CONFIG
except ImportError:
    def with_retry(config=None):
        """简化版with_retry占位，实现与真实装饰器一致的调用签名"""
        def decorator(func):
            """直接返回原函数，确保无retry依赖时代码仍可运行"""
            return func
        return decorator

    LLM_RETRY_CONFIG = None


class LLMClient:
    """针对OpenAI Chat Completion API的轻量封装，统一Report Engine调用入口。"""

    def __init__(self, api_key: str, model_name: str, base_url: Optional[str] = None):
        """
        初始化LLM客户端并保存基础连接信息。

        Args:
            api_key: 用于鉴权的API Token
            model_name: 具体模型ID，用于定位供应商能力
            base_url: 自定义兼容接口地址，默认为OpenAI官方
        """
        if not api_key:
            raise ValueError("Report Engine LLM API key is required.")
        if not model_name:
            raise ValueError("Report Engine model name is required.")

        self.api_key = api_key
        self.base_url = base_url
        self.model_name = model_name
        self.provider = model_name
        # 默认 240s（原 3000s/50min 会让单章 LLM 卡死时拖垮整篇报告）；
        # 单章正常生成实测 20-60s，240s 留 4 倍余量。优先专用 env。
        timeout_fallback = os.getenv("REPORT_LLM_TIMEOUT") or os.getenv("LLM_REQUEST_TIMEOUT") or os.getenv("REPORT_ENGINE_REQUEST_TIMEOUT") or "240"
        try:
            self.timeout = float(timeout_fallback)
        except ValueError:
            self.timeout = 3000.0

        client_kwargs: Dict[str, Any] = {
            "api_key": api_key,
            "max_retries": 0,
        }
        if base_url:
            client_kwargs["base_url"] = base_url
        self.client = OpenAI(**client_kwargs)

    @with_retry(LLM_RETRY_CONFIG)
    def invoke(self, system_prompt: str, user_prompt: str, **kwargs) -> str:
        """
        以非流式方式调用LLM，并返回一次性完成的完整响应。

        降级策略：原始请求 → 脱敏重试 → 截断+脱敏重试 → 返回空

        Args:
            system_prompt: 系统角色提示
            user_prompt: 用户高优先级指令
            **kwargs: 允许透传temperature/top_p等采样参数

        Returns:
            去除首尾空白后的LLM响应文本
        """
        allowed_keys = {"temperature", "top_p", "presence_penalty", "frequency_penalty", "stream"}
        extra_params = {key: value for key, value in kwargs.items() if key in allowed_keys and value is not None}
        timeout = kwargs.pop("timeout", self.timeout)

        def _call(prompt: str) -> str:
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ]
            response = self.client.chat.completions.create(
                model=self.model_name,
                messages=messages,
                timeout=timeout,
                **extra_params,
            )
            if response.choices and response.choices[0].message:
                return self.validate_response(response.choices[0].message.content)
            return ""

        try:
            return _call(user_prompt)
        except Exception as e:
            err_msg = str(e)
            if "Content Exists Risk" not in err_msg and "content_policy_violation" not in err_msg:
                raise

            from ..utils.text_processing import desensitize_text
            logger.warning("Content Risk detected in invoke(), retrying with desensitized prompt...")
            try:
                return _call(desensitize_text(user_prompt))
            except Exception as e2:
                err2 = str(e2)
                if "Content Exists Risk" not in err2 and "content_policy_violation" not in err2:
                    raise

                logger.warning("Content Risk persists, retrying with truncated prompt...")
                try:
                    return _call(desensitize_text(user_prompt[:2000]))
                except Exception as e3:
                    err3 = str(e3)
                    if "Content Exists Risk" in err3 or "content_policy_violation" in err3:
                        logger.error("Content Risk cannot be bypassed in invoke(), returning empty response")
                        return ""
                    raise

    def stream_invoke(self, system_prompt: str, user_prompt: str, **kwargs) -> Generator[str, None, None]:
        """
        流式调用LLM，逐步返回响应内容。
        
        参数:
            system_prompt: 系统提示词。
            user_prompt: 用户提示词。
            **kwargs: 采样参数（temperature、top_p等）。
            
        产出:
            str: 每次yield一段delta文本，方便上层实时渲染。
        """
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        allowed_keys = {"temperature", "top_p", "presence_penalty", "frequency_penalty"}
        extra_params = {key: value for key, value in kwargs.items() if key in allowed_keys and value is not None}
        # 强制使用流式
        extra_params["stream"] = True

        timeout = kwargs.pop("timeout", self.timeout)

        try:
            stream = self.client.chat.completions.create(
                model=self.model_name,
                messages=messages,
                timeout=timeout,
                **extra_params,
            )
            
            for chunk in stream:
                if chunk.choices and len(chunk.choices) > 0:
                    delta = chunk.choices[0].delta
                    if delta and delta.content:
                        yield delta.content
        except Exception as e:
            logger.error(f"流式请求失败: {str(e)}")
            raise e
    
    def _collect_stream(self, system_prompt: str, user_prompt: str, **kwargs) -> str:
        """Helper: collect stream into a string."""
        byte_chunks = []
        for chunk in self.stream_invoke(system_prompt, user_prompt, **kwargs):
            byte_chunks.append(chunk.encode('utf-8'))
        if byte_chunks:
            return b''.join(byte_chunks).decode('utf-8', errors='replace')
        return ""

    def stream_invoke_to_string(self, system_prompt: str, user_prompt: str, **kwargs) -> str:
        """
        流式调用LLM并安全地拼接为完整字符串（避免UTF-8多字节字符截断）。

        降级策略：原始请求 → 脱敏重试 → 截断+脱敏重试 → 返回空

        参数:
            system_prompt: 系统提示词。
            user_prompt: 用户提示词。
            **kwargs: 采样或超时配置。

        返回:
            str: 将所有delta拼接后的完整响应。
        """
        try:
            return self._collect_stream(system_prompt, user_prompt, **kwargs)
        except Exception as e:
            err_msg = str(e)
            if "Content Exists Risk" not in err_msg and "content_policy_violation" not in err_msg:
                raise

            from ..utils.text_processing import desensitize_text
            logger.warning("Content Risk detected, retrying with desensitized prompt...")
            try:
                sanitized = desensitize_text(user_prompt)
                return self._collect_stream(system_prompt, sanitized, **kwargs)
            except Exception as e2:
                err2 = str(e2)
                if "Content Exists Risk" not in err2 and "content_policy_violation" not in err2:
                    raise

                logger.warning("Content Risk persists after desensitization, retrying with truncated prompt...")
                try:
                    truncated = desensitize_text(user_prompt[:2000])
                    return self._collect_stream(system_prompt, truncated, **kwargs)
                except Exception as e3:
                    err3 = str(e3)
                    if "Content Exists Risk" in err3 or "content_policy_violation" in err3:
                        logger.error("Content Risk cannot be bypassed, returning empty response")
                        return ""
                    raise

    @staticmethod
    def validate_response(response: Optional[str]) -> str:
        """兜底处理None/空白字符串，防止上层逻辑崩溃"""
        if response is None:
            return ""
        return response.strip()

    def get_model_info(self) -> Dict[str, Any]:
        """以字典形式返回当前客户端的模型/提供方/基础URL信息"""
        return {
            "provider": self.provider,
            "model": self.model_name,
            "api_base": self.base_url or "default",
        }
