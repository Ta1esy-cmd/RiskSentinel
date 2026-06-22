"""
Deep Search Agent
一个无框架的深度搜索AI代理实现
"""

# DeepSearchAgent 依赖较重（sentence_transformers / torch 等）。其它子系统
# （如 RiskDetectionEngine）只 import InsightEngine.utils 这类轻量子模块，
# 不应因为缺这些重依赖而让整个包 import 失败、进而把风险引擎降级为 local
# 模式（导致爬取的真实数据完全不被分析）。这里做容错：重依赖缺失时降级为
# None，真正使用 DeepSearchAgent 的调用方按需自行处理/报错。
try:
    from .agent import DeepSearchAgent, create_agent
except ImportError as _import_err:
    import warnings
    DeepSearchAgent = None
    create_agent = None
    warnings.warn(
        f"InsightEngine.agent 不可用（缺少可选依赖）：{_import_err}。"
        "仅使用 InsightEngine.utils 的子系统不受影响。",
        ImportWarning,
        stacklevel=2,
    )

from .utils.config import settings, Settings

__version__ = "1.0.0"
__author__ = "Deep Search Agent Team"

__all__ = ["DeepSearchAgent", "create_agent", "settings", "Settings"]
