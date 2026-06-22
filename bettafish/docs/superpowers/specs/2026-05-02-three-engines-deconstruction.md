# BettaFish 模块化解构规格文档 — 第三批：Insight / Media / Query 三引擎

## 文档目的

对 BettaFish 系统中的三个分析引擎（InsightEngine、MediaEngine、QueryEngine）进行模块化解构。由于三引擎共享相同的节点架构（模板模式），本文先分析共享架构，再逐个引擎深入差异。

---

## 一、共享架构分析

### 1.1 核心发现

**三个引擎的节点代码在结构上完全相同。** 差异仅在于：

| 差异维度 | 存储位置 | 性质 |
|---------|---------|------|
| LLM 提示词 | `prompts/prompts.py` | 不同角色定位、工具描述、输出模板 |
| 搜索工具 | `tools/search.py` | 不同 API 后端和搜索方法 |
| 配置 | `utils/config.py` | 不同 API Key、模型名、参数 |
| 状态模型 | `state/state.py` | MediaEngine 的 Search 增加了字段 |
| Agent 编排 | `agent.py` | InsightEngine 额外包含关键词优化、聚类、情感分析 |

### 1.2 共享节点架构

所有引擎包含 7 个类（2 抽象 + 5 具体），组成 4 阶段流水线：

```
┌─────────────────────────────────────────────────────────┐
│                  共享节点流水线                           │
│                                                         │
│  阶段1: 报告结构生成                                     │
│    ReportStructureNode(StateMutationNode)               │
│    → LLM 生成 5 个段落标题和内容指引                      │
│    → 写入 State.paragraphs[]                             │
│                                                         │
│  阶段2: 逐段搜索与摘要 (循环处理每个段落)                  │
│    ┌── FirstSearchNode(BaseNode)                        │
│    │     → LLM 生成搜索查询 + 选择搜索工具                │
│    ├── execute_search_tool()                            │
│    │     → 调用具体搜索引擎 (每引擎不同)                   │
│    ├── FirstSummaryNode(StateMutationNode)              │
│    │     → LLM 根据搜索结果生成段落摘要 (800-1200字)      │
│    └── 反思循环 (MAX_REFLECTIONS 次):                    │
│          ReflectionNode → 新搜索查询                     │
│          execute_search_tool() → 新搜索结果               │
│          ReflectionSummaryNode → 更新摘要 (1000-1500字)  │
│                                                         │
│  阶段3: 报告格式化                                       │
│    ReportFormattingNode(BaseNode)                       │
│    → LLM 将所有段落摘要格式化为完整 Markdown 报告         │
│    → 回退: format_report_manually() (无LLM的模板格式)    │
│                                                         │
│  阶段4: 报告保存                                         │
│    → 保存 .md 报告 + .json 状态文件                      │
└─────────────────────────────────────────────────────────┘
```

### 1.3 共享抽象基类

```python
class BaseNode(ABC):
    """所有节点的抽象基类。"""
    def __init__(self, llm_client: LLMClient, node_name: str = "")
    @abstractmethod
    def run(self, input_data: Any, **kwargs) -> Any
    def validate_input(self, input_data: Any) -> bool   # 默认 True
    def process_output(self, output: Any) -> Any         # 默认透传

class StateMutationNode(BaseNode):
    """可直接修改共享 State 的节点。"""
    @abstractmethod
    def mutate_state(self, input_data: Any, state: State, **kwargs) -> State
```

### 1.4 共享状态模型

```python
@dataclass
class Search:
    query: str
    url: str
    title: str
    content: str
    score: float
    timestamp: str

@dataclass
class Research:
    search_history: List[Search]
    latest_summary: str              # 当前最新摘要
    reflection_iteration: int        # 已完成的反思次数
    is_completed: bool

@dataclass
class Paragraph:
    title: str                       # 段落标题
    content: str                     # LLM 生成的分析指引
    research: Research
    order: int

@dataclass
class State:
    query: str                       # 原始查询
    report_title: str                # 报告标题
    paragraphs: List[Paragraph]
    final_report: str                # 最终 Markdown 报告
    is_completed: bool
    created_at: str
    updated_at: str

    def add_paragraph(self, title, content) -> None
    def save_to_file(self, filepath) -> None
    @classmethod
    def load_from_file(cls, filepath) -> 'State'
```

### 1.5 共享 LLM 客户端

```python
class LLMClient:
    """OpenAI 兼容 LLM 客户端封装。"""

    def invoke(self, system_prompt, user_prompt, **kwargs) -> str:
        """非流式调用。max_tokens=8192。被 @with_retry 装饰。"""

    def stream_invoke(self, system_prompt, user_prompt, **kwargs) -> Generator[str, None, None]:
        """流式生成器。逐chunk返回。"""

    def stream_invoke_to_string(self, system_prompt, user_prompt, **kwargs) -> str:
        """流式收集为完整字符串。（节点首选方法）
        内容安全降级链:
          1. 原始请求
          2. 脱敏重试 (desensitize_text: "网络暴力"→"网络不当言论" 等)
          3. 截断至2000字符+脱敏重试
          4. 返回空字符串
        """

    # 时间注入: 每次调用自动在用户提示前加 "今天的实际时间是{YYYY年MM月DD日HH时MM分}"
```

### 1.6 共享提示词体系

所有引擎使用 6 个同名提示词常量，但内容不同：

| 提示词常量 | 用途 | 输出格式 |
|-----------|------|---------|
| `SYSTEM_PROMPT_REPORT_STRUCTURE` | 生成段落大纲 | JSON `[{title, content}]` |
| `SYSTEM_PROMPT_FIRST_SEARCH` | 首次搜索查询生成 | JSON `{search_query, search_tool, reasoning}` |
| `SYSTEM_PROMPT_REFLECTION` | 反思搜索查询生成 | JSON `{search_query, search_tool, reasoning}` |
| `SYSTEM_PROMPT_FIRST_SUMMARY` | 初始摘要生成 | JSON `{paragraph_latest_state}` |
| `SYSTEM_PROMPT_REFLECTION_SUMMARY` | 反思摘要更新 | JSON `{updated_paragraph_latest_state}` |
| `SYSTEM_PROMPT_REPORT_FORMATTING` | 最终报告格式化 | 纯 Markdown |

### 1.7 共享执行流程

```python
class DeepSearchAgent:
    def research(self, query: str) -> str:
        # 阶段1: 结构生成
        self._generate_report_structure(query)

        # 阶段2: 逐段处理
        self._process_paragraphs()

        # 阶段3: 格式化
        final_report = self._generate_final_report()

        # 阶段4: 保存
        self._save_report(final_report)

        return final_report

    def resume_from_state(self, state_filepath: str) -> str:
        """从JSON恢复State，跳过已完成段落，从断点继续。"""
```

### 1.8 共享 Forum Reader 集成

MediaEngine 和 QueryEngine 的 SummaryNode 可读取 ForumHost 的发言：

```python
# FirstSummaryNode / ReflectionSummaryNode 内部:
try:
    from utils.forum_reader import get_latest_host_speech, format_host_speech_for_prompt
    host_speech = get_latest_host_speech()
    if host_speech:
        message = format_host_speech_for_prompt(host_speech) + message
except ImportError:
    pass
```

---

## 二、InsightEngine — 私有舆情数据库深度分析

### 2.1 定位

**"私有舆情分析师"** — 查询本地数据库中已爬取的社交媒体数据（由 MindSpider 采集），进行深度舆情分析和情感挖掘。

### 2.2 独有特性

| 特性 | 说明 |
|------|------|
| 数据源 | 本地 PostgreSQL/MySQL（不使用 Web 搜索） |
| 搜索工具 | `MediaCrawlerDB` — 直接 SQL 查询 15 张平台表 |
| 关键词优化 | `KeywordOptimizer` — 通过 Qwen LLM 优化搜索词 |
| 聚类采样 | SentenceTransformer 嵌入 + KMeans 聚类 |
| 情感分析 | `multilingual_sentiment_analyzer` — 22 种语言 |
| 反思次数 | 3 次（其他引擎 2 次） |
| 最大段落 | 6 个（其他引擎 5 个） |
| 内容上限 | 500,000 字符（其他引擎 20,000） |

### 2.3 搜索工具：MediaCrawlerDB

```python
class MediaCrawlerDB:
    """查询本地爬取的社交媒体数据库。"""

    async def search_hot_content(self, time_period, limit, source_keyword) -> DBResponse:
        """热点内容搜索。
        UNION ALL 查询 6 个内容表。
        热度公式: likes*1 + comments*5 + shares*10 + views*0.1 + danmaku*0.5
        """

    async def search_topic_globally(self, topic, limit_per_table) -> DBResponse:
        """全平台主题搜索。
        对所有 15 张表执行 LIKE 查询（标题、描述、内容、标签、source_keyword）。
        """

    async def search_topic_by_date(self, topic, start_date, end_date, limit_per_table) -> DBResponse:
        """按日期范围搜索。同全局搜索，增加时间过滤。"""

    async def get_comments_for_topic(self, topic, limit) -> DBResponse:
        """获取评论。UNION ALL 查询 7 个评论表，按时间降序。"""

    async def search_topic_on_platform(self, platform, topic, start_date, end_date, limit) -> DBResponse:
        """单平台定向搜索。内容和评论表同时查询。"""
```

**查询的 15 张表：**

| 内容表 (6) | 评论表 (7) | 其他 (2) |
|-----------|-----------|---------|
| `bilibili_video` | `bilibili_video_comment` | `daily_news` |
| `douyin_aweme` | `douyin_aweme_comment` | — |
| `kuaishou_video` | `kuaishou_video_comment` | — |
| `weibo_note` | `weibo_note_comment` | — |
| `xhs_note` | `xhs_note_comment` | — |
| `zhihu_content` | `zhihu_comment` | — |
| — | `tieba_comment` | — |

### 2.4 独有处理管道

```
FirstSearchNode → LLM → {search_query, search_tool}
                              │
                              v
                    KeywordOptimizer.optimize_keywords()
                    (Qwen LLM: 扩展为多个自然语言关键词)
                              │
                              v
                    对每个优化关键词执行 MediaCrawlerDB 查询
                              │
                              v
                    _deduplicate_results()  (URL+内容去重)
                              │
                              v
                    _cluster_and_sample_results()
                    (SentenceTransformer嵌入 → KMeans聚类 → 采样代表性结果)
                              │
                              v
                    _perform_sentiment_analysis()
                    (22种语言情感分析 → 正面/负面/中性分布)
                              │
                              v
                    FirstSummaryNode → LLM → 段落摘要
                    (注入情感分析结果到搜索结果中)
```

### 2.5 LLM 配置

```python
INSIGHT_ENGINE_API_KEY = "sk-..."       # 阿里 DashScope
INSIGHT_ENGINE_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
INSIGHT_ENGINE_MODEL_NAME = "qwen-turbo"  # 实际配置
# 推荐默认: kimi-k2-0711-preview via Moonshot

# 额外依赖:
KEYWORD_OPTIMIZER_API_KEY = "sk-..."    # Qwen via SiliconFlow
KEYWORD_OPTIMIZER_MODEL_NAME = "qwen-turbo"
```

### 2.6 提示词特点

- **角色定位**："专业的舆情分析师和报告架构师"
- **工具列表**：6 种 — `search_hot_content`, `search_topic_globally`, `search_topic_by_date`, `get_comments_for_topic`, `search_topic_on_platform`, `analyze_sentiment`
- **摘要要求**：800-1200 字，5-8 条引用，精确数据统计，情感分布，平台比较
- **报告模板**：情感可视化（emoji）、引用块、平台对比表、情感演变轨迹
- **报告风格**："深度民意分析报告"，侧重社会心理学分析、群体差异、深层动因

### 2.7 输出

- **格式**：Markdown（≥10,000 字）
- **文件**：`insight_engine_streamlit_reports/deep_search_report_{query}_{timestamp}.md`
- **状态**：`insight_engine_streamlit_reports/state_{query}_{timestamp}.json`
- **显示**：Streamlit 页面 `http://localhost:8501`

---

## 三、MediaEngine — 多模态网络内容分析

### 3.1 定位

**"多媒体内容分析师"** — 使用外部 AI 搜索 API（Bocha/Anspire）获取多模态搜索结果（网页+图片+结构化数据），进行跨媒体融合分析。

### 3.2 独有特性

| 特性 | 说明 |
|------|------|
| 数据源 | 外部 API — Bocha AI Search 或 Anspire API |
| 搜索工具 | `BochaMultimodalSearch` / `AnspireAISearch` |
| 多模态 | 网页 + 图片 + AI摘要 + 结构化卡片（天气/股票/百科） |
| 双后端 | BochaAPI（默认）/ AnspireAPI，通过 `SEARCH_TOOL_TYPE` 切换 |
| Forum 集成 | 读取 ForumHost 发言融入分析 |

### 3.3 搜索工具：BochaMultimodalSearch

```python
class BochaMultimodalSearch:
    """Bocha AI 多模态搜索。"""

    def comprehensive_search(self, query, max_results=10) -> BochaResponse:
        """综合搜索: 网页 + 图片 + AI摘要 + 结构化卡片。"""

    def web_search_only(self, query, max_results=15) -> BochaResponse:
        """纯网页搜索，无AI摘要。"""

    def search_for_structured_data(self, query) -> BochaResponse:
        """结构化数据搜索: 天气、股票、百科、医疗等卡片。"""

    def search_last_24_hours(self, query) -> BochaResponse:
        """最近24小时搜索。freshness='oneDay'。"""

    def search_last_week(self, query) -> BochaResponse:
        """最近一周搜索。freshness='oneWeek'。"""

# 返回数据结构:
@dataclass
class BochaResponse:
    query: str
    conversation_id: str
    answer: str                        # AI生成的摘要
    follow_ups: List[str]              # 后续问题
    webpages: List[WebpageResult]      # 网页结果
    images: List[ImageResult]          # 图片结果
    modal_cards: List[ModalCardResult] # 结构化卡片 (weather_china, stock, baike_pro, medical_common)
```

### 3.4 备选后端：AnspireAISearch

```python
class AnspireAISearch:
    """更简单的搜索后端。无图片、无AI摘要、无结构化卡片。"""
    # 3种工具: comprehensive_search, search_last_24_hours, search_last_week
    # 返回: AnspireResponse {webpages: List[WebpageResult], score}
```

后端选择通过工厂函数：
```python
def create_agent():
    if settings.SEARCH_TOOL_TYPE == "BochaAPI":
        return DeepSearchAgent()       # 使用 BochaMultimodalSearch
    else:
        return AnspireSearchAgent()    # 子类，覆盖搜索引擎为 AnspireAISearch
```

### 3.5 Agent 子类

```python
class AnspireSearchAgent(DeepSearchAgent):
    """使用 Anspire API 替代 Bocha 的 MediaEngine 变体。"""
    def _initialize_search_tool(self):
        return AnspireAISearch(settings.ANSPIRE_API_KEY, settings.ANSPIRE_BASE_URL)
```

### 3.6 LLM 配置

```python
MEDIA_ENGINE_API_KEY = "sk-..."       # 阿里 DashScope
MEDIA_ENGINE_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
MEDIA_ENGINE_MODEL_NAME = "qwen-max"  # 实际配置
# 推荐默认: gemini-2.5-pro via aihubmix

# 搜索配置:
SEARCH_TOOL_TYPE = "AnspireAPI"        # 或 "BochaAPI"
BOCHA_WEB_SEARCH_API_KEY = "..."
ANSPIRE_API_KEY = "..."
ANSPIRE_BASE_URL = "..."
```

### 3.7 提示词特点

- **角色定位**："专业的多媒体内容分析师"
- **工具列表**：5 种 — `comprehensive_search`, `web_search_only`, `search_for_structured_data`, `search_last_24_hours`, `search_last_week`
- **摘要要求**：800-1200 字，多源信息集成，以"电影分镜"概念描述视觉内容
- **报告模板**：视觉内容深度分析表、跨媒体一致性分析、多维度影响力比较
- **报告风格**："全景式多模态分析报告"，侧重多媒体融合、跨媒体趋势

### 3.8 输出

- **格式**：Markdown（≥10,000 字）
- **文件**：`media_engine_streamlit_reports/deep_search_report_{query}_{timestamp}.md`
- **状态**：`media_engine_streamlit_reports/state_{query}_{timestamp}.json`
- **显示**：Streamlit 页面 `http://localhost:8502`

---

## 四、QueryEngine — 实时网络新闻搜索

### 4.1 定位

**"深度调查新闻分析师"** — 使用 Tavily API 进行实时网络新闻搜索，侧重事实核查、谣言破除和多源验证。

### 4.2 独有特性

| 特性 | 说明 |
|------|------|
| 数据源 | 外部 API — Tavily News Search |
| 搜索工具 | `TavilyNewsAgency` — 6 种新闻搜索工具 |
| 特色 | 基于日期的新闻搜索、AI 答案摘要 |
| Forum 集成 | 读取 ForumHost 发言融入分析 |
| 最轻量 | 无关键词优化、无聚类、无情感分析 |

### 4.3 搜索工具：TavilyNewsAgency

```python
class TavilyNewsAgency:
    """Tavily 新闻搜索。"""

    def basic_search_news(self, query, max_results=7) -> TavilyResponse:
        """快速通用新闻搜索。topic='general'。"""

    def deep_search_news(self, query) -> TavilyResponse:
        """深度搜索: AI生成摘要，最多20条结果。"""

    def search_news_last_24_hours(self, query) -> TavilyResponse:
        """最近24小时新闻。"""

    def search_news_last_week(self, query) -> TavilyResponse:
        """最近一周新闻。"""

    def search_images_for_news(self, query) -> TavilyResponse:
        """新闻相关图片搜索。"""

    def search_news_by_date(self, query, start_date, end_date) -> TavilyResponse:
        """按日期范围搜索。格式: YYYY-MM-DD。
        参数验证失败时回退到 basic_search_news。"""

# 返回数据结构:
@dataclass
class TavilyResponse:
    query: str
    answer: str                          # AI生成的答案摘要
    results: List[SearchResult]          # 搜索结果
    images: List[ImageResult]            # 图片
    response_time: float                 # 响应时间
```

### 4.4 LLM 配置

```python
QUERY_ENGINE_API_KEY = "sk-..."        # 阿里 DashScope
QUERY_ENGINE_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
QUERY_ENGINE_MODEL_NAME = "qwen-turbo"  # 实际配置
# 推荐默认: deepseek-chat via DeepSeek

# 搜索配置:
TAVILY_API_KEY = "tvly-dev-..."         # Tavily API
```

### 4.5 提示词特点

- **角色定位**："专业的新闻分析师和深度内容创作专家"
- **工具列表**：6 种 — `basic_search_news`, `deep_search_news`, `search_news_last_24_hours`, `search_news_last_week`, `search_images_for_news`, `search_news_by_date`
- **输出格式**：额外包含 `start_date` 和 `end_date` 字段（用于日期搜索工具）
- **摘要要求**：100 字至少 2-3 个具体信息点，多方验证，时间线组织，谣言破除
- **报告模板**：事件时间线表、多方报告比较、事实核查验证部分、权威来源列表
- **报告风格**："深度调查新闻分析报告"，侧重事实核查、来源可信度评级

### 4.6 输出

- **格式**：Markdown（≥10,000 字）
- **文件**：`query_engine_streamlit_reports/deep_search_report_{query}_{timestamp}.md`
- **状态**：`query_engine_streamlit_reports/state_{query}_{timestamp}.json`
- **显示**：Streamlit 页面 `http://localhost:8503`

---

## 五、三引擎对比总结

### 5.1 数据源对比

```
InsightEngine              MediaEngine              QueryEngine
    │                          │                        │
    v                          v                        v
PostgreSQL/MySQL          Bocha/Anspire API         Tavily API
(本地爬取数据)           (多模态网络搜索)          (新闻搜索)
    │                          │                        │
    │ 15张表                   │ 网页+图片+卡片         │ 网页+图片+AI答案
    │ LIKE查询                 │ AI摘要                 │ 相关性评分
    │ 热度计算                 │ 后续问题               │ 发布日期
    │                          │                        │
    v                          v                        v
关键词优化               单次搜索(无优化)          单次搜索(无优化)
聚类采样                 直接使用                  直接使用
情感分析                 无                       无
```

### 5.2 功能对比

| 功能 | Insight | Media | Query |
|------|---------|-------|-------|
| 关键词优化 (LLM) | 有 | 无 | 无 |
| 多关键词搜索 | 有（每个优化词一次） | 无 | 无 |
| 结果聚类 (ML) | 有（SentenceTransformer + KMeans） | 无 | 无 |
| 情感分析 (22语) | 有 | 无 | 无 |
| 多模态结果 | 无 | 有（图片+卡片+AI摘要） | 部分（图片+AI答案） |
| Forum Host 读取 | 无 | 有 | 有 |
| 日期范围搜索 | 有（SQL） | 有（API参数） | 有（API参数） |
| 反思次数 | 3 | 2 | 2 |
| 最大段落数 | 6 | 5 | 5 |
| 内容上限 | 500,000 | 20,000 | 20,000 |

### 5.3 搜索工具对比

| InsightEngine | MediaEngine | QueryEngine |
|--------------|-------------|-------------|
| `search_hot_content` | `comprehensive_search` | `basic_search_news` |
| `search_topic_globally` | `web_search_only` | `deep_search_news` |
| `search_topic_by_date` | `search_for_structured_data` | `search_news_last_24_hours` |
| `get_comments_for_topic` | `search_last_24_hours` | `search_news_last_week` |
| `search_topic_on_platform` | `search_last_week` | `search_images_for_news` |
| `analyze_sentiment` | — | `search_news_by_date` |

### 5.4 可复用边界

| 组件 | 独立性 | 说明 |
|------|--------|------|
| **节点流水线架构** | 完全独立 | 模板模式，替换 prompts+tools+config 即可复用 |
| **State 数据模型** | 完全独立 | 纯数据类，无外部依赖 |
| **LLMClient 封装** | 完全独立 | OpenAI 兼容客户端+内容安全降级 |
| **MediaCrawlerDB** | 独立（需数据库） | 本地舆情数据查询引擎 |
| **BochaMultimodalSearch** | 完全独立 | 多模态搜索 API 封装 |
| **TavilyNewsAgency** | 完全独立 | 新闻搜索 API 封装 |
| **KeywordOptimizer** | 完全独立 | LLM 关键词扩展工具 |
| **聚类采样模块** | 完全独立 | SentenceTransformer + KMeans |
| **情感分析模块** | 完全独立 | 22 语言情感分析 |

### 5.5 复用建议

1. **抽取模板引擎**：三引擎的节点代码几乎相同，可抽象为通用 `ResearchAgent` 基类，通过配置注入 prompts + tools
2. **搜索工具可插拔**：`MediaCrawlerDB`、`BochaMultimodalSearch`、`TavilyNewsAgency` 可作为可插拔的搜索后端
3. **InsightEngine 的增强管道**（关键词优化→聚类→情感分析）可作为可选中间件叠加到任何引擎
4. **Forum Host 集成**：可应用于任何需要跨 Agent 信息融合的场景

---

## 六、跨所有引擎的完整数据流

```
用户查询 → Flask(5000) → 前端界面
                              │
                ┌─────────────┼─────────────┐
                v             v             v
         InsightEngine  MediaEngine   QueryEngine
            (8501)        (8502)        (8503)
                │             │             │
                v             v             v
         MediaCrawlerDB  Bocha/Anspire   Tavily
         (PostgreSQL)    (Web API)       (Web API)
                │             │             │
                v             v             v
         关键词优化      直接搜索        直接搜索
         多次搜索
         聚类+情感
                │             │             │
                v             v             v
         LLM摘要+反思    LLM摘要+反思    LLM摘要+反思
                │             │             │
                v             v             v
         Markdown报告    Markdown报告    Markdown报告
                │             │             │
                v             v             v
         logs/insight.log  logs/media.log  logs/query.log
                │             │             │
                └─────────────┼─────────────┘
                              v
                        ForumEngine
                        (LogMonitor)
                              │
                              v
                        ForumHost (LLM)
                              │
                              v
                        forum.log → Socket.IO → 前端
                              │
                              │ 反馈: Host发言 → Media/Query 的 SummaryNode
                              v
         ┌────────────────────────────────────────────┐
         │            ReportEngine                     │
         │  消费: 3份Markdown报告 + forum.log          │
         │  产出: 结构化HTML/PDF报告                   │
         └────────────────────────────────────────────┘
                              │
                              v
         ┌────────────────────────────────────────────┐
         │            History Module                   │
         │  跟踪: 会话状态、引擎进度、断点恢复         │
         └────────────────────────────────────────────┘
```
