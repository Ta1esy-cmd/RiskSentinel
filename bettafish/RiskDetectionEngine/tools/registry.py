"""工具注册表 - 自动发现和管理所有工具实例"""

from typing import Dict
from .base import BaseTool


class ToolRegistry:
    _tools: Dict[str, BaseTool] = {}

    def register(self, tool: BaseTool) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> BaseTool | None:
        return self._tools.get(name)

    def get_all_tools(self) -> list[BaseTool]:
        return list(self._tools.values())

    def get_openai_tools(self) -> list[dict]:
        return [tool.to_openai_tool() for tool in self._tools.values()]

    def list_tool_names(self) -> list[str]:
        return list(self._tools.keys())


registry = ToolRegistry()


def setup_default_tools() -> ToolRegistry:
    from .baidu_search import BaiduSearchTool
    from .bing_search import BingSearchTool
    from .piyao_scraper import PiyaoScraperTool
    from .jiaozhen_scraper import JiaozhenScraperTool
    from .knowledge_graph import KnowledgeGraphTool

    tool_classes = [
        BaiduSearchTool,
        BingSearchTool,
        PiyaoScraperTool,
        JiaozhenScraperTool,
        KnowledgeGraphTool,
    ]

    for cls in tool_classes:
        try:
            registry.register(cls())
        except Exception as e:
            import logging
            logging.warning(f"注册工具 {cls.__name__} 失败: {e}")

    return registry
