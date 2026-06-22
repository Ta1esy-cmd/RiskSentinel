import os
import json
import asyncio
import re
from datetime import datetime
from typing import Optional

# 延迟导入：openai / utils.retry_helper 仅在真正实例化或调用 LLM 时才需要。
# 这样在未安装 openai 的环境下仍可 import 本模块（供纯规则引擎、测试、
# 类型标注使用），把「缺依赖」的失败推迟到真正发起 LLM 调用的那一刻。
OpenAI = None
with_retry = None
LLM_RETRY_CONFIG = None


def _load_openai():
    global OpenAI
    if OpenAI is None:
        from openai import OpenAI as _OpenAI
        OpenAI = _OpenAI
    return OpenAI


def _load_retry():
    global with_retry, LLM_RETRY_CONFIG
    if with_retry is None:
        from utils.retry_helper import with_retry as _with_retry, LLM_RETRY_CONFIG as _cfg
        with_retry = _with_retry
        LLM_RETRY_CONFIG = _cfg
    return with_retry, LLM_RETRY_CONFIG


def desensitize_text(text: str) -> str:
    for word in ["死", "杀", "血", "暴", "枪", "炸", "毒", "裸"]:
        text = text.replace(word, "*")
    return text


class LLMClient:
    def __init__(self, api_key: str, model_name: str, base_url: Optional[str] = None,
                 timeout: Optional[float] = None):
        self.api_key = api_key
        self.model_name = model_name
        self.base_url = base_url

        # 超时分两套，避免分析引擎与报告万字生成互相污染：
        # - 分析引擎（短问答+JSON，响应 5-30s）传 timeout=120，单条卡死 2 分钟即超时；
        # - ReportEngine 万字生成可能 60-180s，不传 timeout → 读 LLM_REQUEST_TIMEOUT（默认 1800）。
        if timeout is not None:
            self.timeout = float(timeout)
        else:
            timeout_str = os.getenv("LLM_REQUEST_TIMEOUT") or "1800"
            self.timeout = float(timeout_str)

        # 延迟到实例化时才加载 openai 与重试装饰器（模块导入不依赖它们）。
        openai_cls = _load_openai()
        retry_deco, retry_cfg = _load_retry()

        client_kwargs = {"api_key": api_key, "max_retries": 0}
        if base_url:
            client_kwargs["base_url"] = base_url
        self.client = openai_cls(**client_kwargs)
        # 运行时把重试装饰器绑定到本实例的 invoke，等价于原先的 @with_retry。
        self.invoke = retry_deco(retry_cfg)(self._invoke_impl)

    def _invoke_impl(self, system_prompt: str, user_prompt: str, **kwargs) -> str:
        current_time = datetime.now().strftime("%Y年%m月%d日%H时%M分")
        time_prefix = f"今天的实际时间是{current_time}"
        full_user_prompt = f"{time_prefix}\n{user_prompt}"

        allowed_keys = {"temperature", "top_p", "presence_penalty", "frequency_penalty"}
        extra_params = {k: v for k, v in kwargs.items() if k in allowed_keys}

        try:
            response = self.client.chat.completions.create(
                model=self.model_name,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": full_user_prompt},
                ],
                max_tokens=8192,
                timeout=self.timeout,
                **extra_params,
            )
            if response.choices and response.choices[0].message:
                return self.validate_response(response.choices[0].message.content)
            return ""
        except Exception as e:
            err_msg = str(e)
            if "Content Exists Risk" in err_msg or "content_policy_violation" in err_msg:
                try:
                    response = self.client.chat.completions.create(
                        model=self.model_name,
                        messages=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": desensitize_text(full_user_prompt)},
                        ],
                        max_tokens=8192,
                        timeout=self.timeout,
                        **extra_params,
                    )
                    if response.choices and response.choices[0].message:
                        return self.validate_response(response.choices[0].message.content)
                except Exception:
                    pass
                try:
                    response = self.client.chat.completions.create(
                        model=self.model_name,
                        messages=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": desensitize_text(full_user_prompt[:2000])},
                        ],
                        max_tokens=8192,
                        timeout=self.timeout,
                        **extra_params,
                    )
                    if response.choices and response.choices[0].message:
                        return self.validate_response(response.choices[0].message.content)
                except Exception:
                    pass
                return ""
            raise

    async def ainvoke(self, system_prompt: str, user_prompt: str, **kwargs) -> str:
        return await asyncio.to_thread(self.invoke, system_prompt, user_prompt, **kwargs)

    def validate_response(self, content: str) -> str:
        if content:
            return content.strip()
        return ""

    @staticmethod
    def parse_json_response(text: str):
        if not text:
            return None
        text = text.strip()
        try:
            return json.loads(text)
        except (json.JSONDecodeError, TypeError):
            pass

        code_block_match = re.search(r'```(?:json)?\s*\n?(.*?)\n?```', text, re.DOTALL)
        if code_block_match:
            try:
                return json.loads(code_block_match.group(1).strip())
            except (json.JSONDecodeError, TypeError):
                pass

        json_match = re.search(r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}', text, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group(0))
            except (json.JSONDecodeError, TypeError):
                pass

        json_match = re.search(r'\[[^\[\]]*(?:\[[^\[\]]*\][^\[\]]*)*\]', text, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group(0))
            except (json.JSONDecodeError, TypeError):
                pass

        return None
