"""工具抽象基类"""

from abc import ABC, abstractmethod
from typing import Any


class BaseTool(ABC):
    """所有信息源工具的抽象基类"""

    name: str = ""
    description: str = ""
    parameters_schema: dict[str, Any] = {}

    @abstractmethod
    async def run(self, **kwargs) -> str:
        """执行工具并返回结果字符串"""
        ...

    def to_openai_tool(self) -> dict[str, Any]:
        """转换为 OpenAI function calling 格式"""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters_schema,
            },
        }
