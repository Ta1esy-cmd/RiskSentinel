# News-Agent 谣言检测混合系统 — 完整设计方案

## 一、项目现状诊断

### 1.1 系统概述

News-Agent 是一个基于 LLM 的谣言检测混合系统，核心流程为 7 步管道：

```
输入文本 → 声明提取 → 证据收集(并行) → 交叉验证 → 可信度评估 + 有害内容检测(并行) → 判决生成 → 报告输出
```

**技术栈**：Zhipu GLM (zai-sdk) + FastAPI + Gradio + 9 个搜索工具 + 5 个有害内容分析器 + PDF/HTML/Markdown 报告

### 1.2 已发现的架构问题

| # | 问题 | 严重程度 | 影响 |
|---|------|---------|------|
| 1 | **双模块冗余** — `analysis/` 下有 5 个独立函数文件（claim_extractor, cross_referencer 等）从未被调用，与 `pipeline.py` 的内联实现完全重复 | 高 | 维护混乱，新增功能时不知道改哪个 |
| 2 | **工具同质化** — 9 个搜索工具中 6 个最终都是爬取百度 HTML 页面（baidu、bing、piyao、jiaozhen、weibo、zhihu），仅 Tavily 用正规 API | 高 | 搜索结果高度重叠，浪费 LLM token |
| 3 | **无持久化** — `api/store.py` 用内存 dict 存储任务，重启即丢 | 中 | 生产不可用 |
| 4 | **LLM 调用过多** — 最少 6 次，开启 self-consistency 和 Devil's Advocate 后可达 10+ 次 | 中 | 延迟高、成本高 |
| 5 | **管道硬编码** — 7 步管道写死在 `pipeline.py` 的一个 `run()` 方法中（405行），无法灵活编排 | 高 | 难以扩展、测试、复用 |
| 6 | **配置膨胀** — `config/prompts.py` 有 527 行纯字符串常量 | 中 | 难以维护 |
| 7 | **UI/逻辑耦合** — `gradio_app.py` 有 567 行，HTML 渲染逻辑与分析逻辑混杂 | 中 | 难以维护和替换前端 |

---

## 二、目标架构

### 2.1 设计原则

1. **管道即数据** — 分析步骤可配置、可组合、可插拔
2. **工具可发现** — 搜索工具通过能力标签自动选择，而非全量并行
3. **存储可替换** — 抽象存储层，支持内存/文件/数据库
4. **接口统一** — Web/API/CLI 共用同一套核心管道
5. **模型可替换** — 不绑定单一 LLM 提供商

### 2.2 目标模块图

```
news-agent/
├── config/                     # 配置中心
│   ├── settings.py             # 环境变量 + pydantic-settings（保留）
│   ├── prompts/                # 提示词模板（按模块拆分）
│   │   ├── claim.py
│   │   ├── evidence.py
│   │   ├── harmful/
│   │   │   ├── narrative.py
│   │   │   ├── emotional.py
│   │   │   ├── ethnic.py
│   │   │   ├── depth.py
│   │   │   └── cyberbullying.py
│   │   └── verdict.py
│   ├── credibility.py          # 来源可信度规则（保留）
│   └── examples.py             # Few-shot 示例（保留）
│
├── llm/                        # LLM 抽象层（新增）
│   ├── base.py                 # BaseLLMClient 接口
│   ├── zhipu.py                # 智谱 GLM 实现
│   ├── openai_compat.py        # OpenAI 兼容接口（DeepSeek/Qwen 等）
│   └── retry.py                # 重试 + 限流策略
│
├── models/                     # 数据模型（从 agent/state.py 提取）
│   ├── evidence.py             # EvidenceItem
│   ├── harmful.py              # 5 个有害内容结果模型 + HarmfulContentAssessment
│   ├── analysis.py             # AnalysisResult
│   └── pipeline.py             # PipelineState
│
├── tools/                      # 搜索工具（重构）
│   ├── base.py                 # BaseTool（保留）
│   ├── registry.py             # ToolRegistry（增强：能力标签）
│   ├── search/                 # 通用搜索
│   │   ├── tavily.py           # Tavily API
│   │   ├── baidu.py            # 百度搜索
│   │   └── bing.py             # 必应搜索
│   ├── fact_check/             # 事实核查专用
│   │   ├── piyao.py            # 中国互联网联合辟谣平台
│   │   └── jiaozhen.py         # 腾讯较真
│   ├── social/                 # 社交平台（改为 API）
│   │   ├── weibo.py            # 微博（改用真实 API）
│   │   └── zhihu.py            # 知乎（改用真实 API）
│   ├── knowledge/              # 知识库
│   │   ├── knowledge_graph.py  # 百科 + 问答 + 维基 + 政府
│   │   └── news.py             # 新闻 API
│   └── router.py               # 智能工具路由（新增）
│
├── pipeline/                   # 可编排管道（重构核心）
│   ├── engine.py               # PipelineEngine — 管道执行引擎
│   ├── steps/                  # 可插拔步骤
│   │   ├── base.py             # BaseStep 接口
│   │   ├── claim_extraction.py # 声明提取
│   │   ├── evidence_gathering.py # 证据收集
│   │   ├── cross_reference.py  # 交叉验证
│   │   ├── credibility.py      # 可信度评估
│   │   ├── harmful_detection.py # 有害内容检测
│   │   └── verdict.py          # 判决生成
│   └── config.py               # 管道配置（步骤顺序、并行策略、超时）
│
├── analyzers/                  # 有害内容分析器（从 analysis/ 重构）
│   ├── base.py                 # BaseAnalyzer（保留，增强）
│   ├── narrative.py
│   ├── emotional.py
│   ├── ethnic.py
│   ├── depth.py
│   └── cyberbullying.py
│
├── storage/                    # 存储抽象层（新增）
│   ├── base.py                 # BaseStorage 接口
│   ├── memory.py               # 内存实现（开发用）
│   ├── file.py                 # JSON 文件实现
│   └── database.py             # SQLite/PostgreSQL 实现
│
├── reports/                    # 报告生成（从 report/ 重命名）
│   ├── base.py                 # BaseReportGenerator 接口
│   ├── pdf.py
│   ├── html.py
│   ├── markdown.py
│   └── templates/              # Jinja2 模板文件
│       ├── report.html.j2
│       └── report.md.j2
│
├── api/                        # API 层（保留，增强）
│   ├── app.py
│   ├── deps.py                 # 依赖注入
│   ├── schemas.py
│   └── routes/
│       ├── health.py
│       ├── rumor.py
│       └── history.py          # 历史记录 API（新增）
│
├── ui/                         # 前端（可选升级路径）
│   └── gradio_app.py           # 保留 Gradio（短期）
│
├── cli/                        # 命令行（保留）
│   └── main.py
│
├── run.py                      # 统一入口（保留）
└── requirements.txt
```

---

## 三、核心重构方案

### 3.1 LLM 抽象层（新增 `llm/`）

**现状问题**：直接依赖 `zai-sdk`，LLM 调用散落在 `agent/core.py`、`pipeline.py`、各 analyzer 中。

**方案**：

```python
# llm/base.py
class BaseLLMClient(ABC):
    @abstractmethod
    async def chat(self, messages: list[dict], tools: list[dict] = None,
                   temperature: float = 0.1, max_tokens: int = 4096) -> dict: ...

    @abstractmethod
    async def chat_stream(self, messages: list[dict], **kwargs) -> AsyncIterator[str]: ...

    def parse_json(self, text: str) -> dict | list | None:
        """通用 JSON 解析（从 core.py 提取）"""
        ...
```

```python
# llm/zhipu.py
class ZhipuLLMClient(BaseLLMClient):
    """智谱 GLM 实现，封装 zai-sdk + tenacity 重试"""
    ...

# llm/openai_compat.py
class OpenAICompatLLMClient(BaseLLMClient):
    """OpenAI 兼容接口，支持 DeepSeek、Qwen、Moonshot 等"""
    ...
```

**迁移路径**：`agent/core.py` 中的 `chat()`/`achat()` 方法迁移到此层，`Pipeline` 和 `BaseAnalyzer` 通过构造函数接收 `LLMClient` 实例。

---

### 3.2 可编排管道（重构 `pipeline/`）

**现状问题**：`pipeline.py` 是一个 405 行的单文件，所有步骤硬编码在 `run()` 中。

**方案**：

```python
# pipeline/steps/base.py
class PipelineStep(ABC):
    name: str
    description: str

    @abstractmethod
    async def execute(self, context: PipelineContext) -> PipelineContext: ...

    @abstractmethod
    async def execute_stream(self, context: PipelineContext) -> AsyncIterator[dict]: ...
```

```python
# pipeline/engine.py
class PipelineEngine:
    def __init__(self, steps: list[PipelineStep], config: PipelineConfig):
        self.steps = steps
        self.config = config  # 定义并行策略、超时、重试

    async def run(self, claim: str) -> AnalysisResult:
        context = PipelineContext(claim=claim)
        for step in self.steps:
            context = await step.execute(context)
        return context.to_result()

    async def run_stream(self, claim: str) -> AsyncIterator[dict]:
        context = PipelineContext(claim=claim)
        for step in self.steps:
            yield {"type": "step_start", "step": step.name}
            async for event in step.execute_stream(context):
                yield event
            yield {"type": "step_done", "step": step.name}
```

**并行策略配置**：

```python
# pipeline/config.py
class PipelineConfig:
    steps: list[str] = [
        "claim_extraction",
        "evidence_gathering",
        "cross_reference",
        "parallel:credibility,harmful_detection",  # 冒号后为并行组
        "verdict",
    ]
    step_timeout: dict[str, int] = {
        "evidence_gathering": 30,
        "harmful_detection": 45,
    }
    max_claims: int = 3
    devils_advocate: bool = True
```

**优势**：
- 步骤可单独测试
- 可通过配置动态调整步骤顺序
- 可跳过或替换某个步骤
- 并行策略可配置

---

### 3.3 智能工具路由（新增 `tools/router.py`）

**现状问题**：6 个工具都爬百度，搜索结果高度重叠；每次对每个 claim 都跑全部工具。

**方案**：

```python
# tools/router.py
class ToolRouter:
    """根据查询类型智能选择工具子集"""

    # 工具能力标签
    TOOL_CAPABILITIES = {
        "tavily_search":     {"general", "news", "fact_check"},
        "baidu_search":      {"general", "chinese_web"},
        "bing_search":       {"general", "international"},
        "piyao_search":      {"fact_check", "rumor_db"},
        "jiaozhen_search":   {"fact_check", "rumor_db"},
        "weibo_search":      {"social", "weibo"},
        "zhihu_search":      {"social", "qa"},
        "news_search":       {"news"},
        "knowledge_graph":   {"encyclopedia", "government", "reference"},
    }

    def select_tools(self, claim: str, evidence_count: int = 0) -> list[str]:
        """根据声明内容选择最佳工具组合（最多 4 个，避免冗余）"""
        tools = set()

        # 必选：事实核查
        tools.update(["piyao_search", "jiaozhen_search"])

        # 按内容类型补充
        if self._is_news_like(claim):
            tools.update(["news_search", "tavily_search"])
        elif self._is_social_topic(claim):
            tools.update(["weibo_search", "baidu_search"])
        else:
            tools.update(["baidu_search", "knowledge_graph"])

        # 去除无 key 的工具
        return [t for t in tools if self._is_available(t)][:4]
```

**搜索去重**：对多工具返回的结果进行 URL 去重 + 内容相似度去重（简单的 Jaccard 文本相似度）。

---

### 3.4 存储层（新增 `storage/`）

**现状问题**：内存 dict，重启丢失。

**方案**：

```python
# storage/base.py
class BaseStorage(ABC):
    @abstractmethod
    async def save_task(self, task_id: str, data: dict): ...

    @abstractmethod
    async def get_task(self, task_id: str) -> dict | None: ...

    @abstractmethod
    async def list_tasks(self, limit: int = 50) -> list[dict]: ...

    @abstractmethod
    async def save_analysis(self, task_id: str, result: AnalysisResult): ...

    @abstractmethod
    async def get_analysis(self, task_id: str) -> AnalysisResult | None: ...
```

**实现优先级**：
1. `memory.py` — 开发用，零配置
2. `file.py` — JSON 文件存储，单机部署
3. `database.py` — SQLite（中期）/ PostgreSQL（长期）

---

### 3.5 报告模板化（重构 `reports/`）

**现状问题**：HTML/Markdown 报告的生成逻辑包含大量字符串拼接和内联模板。

**方案**：将 HTML 和 Markdown 报告改为 Jinja2 模板文件，分离数据和渲染。

```python
# reports/base.py
class BaseReportGenerator(ABC):
    @abstractmethod
    async def generate(self, result: AnalysisResult, output_path: Path) -> Path: ...
```

```html
<!-- reports/templates/report.html.j2 -->
<!DOCTYPE html>
<html>
<head><title>谣言检测报告 - {{ result.risk_level }}</title></head>
<body>
  <h1>{{ result.verdict }}</h1>
  {% for claim in result.extracted_claims %}
    <div class="claim">{{ claim }}</div>
  {% endfor %}
  ...
</body>
</html>
```

---

## 四、数据流设计

### 4.1 完整分析流程

```
用户输入
  │
  ▼
┌──────────────────────────────────────────────────────────┐
│  PipelineEngine                                          │
│                                                          │
│  Step 1: ClaimExtraction                                 │
│    └─ LLM: 提取原子声明 (max 3)                           │
│                                                          │
│  Step 2: EvidenceGathering                               │
│    ├─ ToolRouter.select_tools(claim) → 最多 4 个工具       │
│    ├─ 对每个 claim × 每个工具 并行调用                      │
│    ├─ 结果去重 (URL + 内容相似度)                          │
│    └─ 可信度预评分 (get_credibility_score)                 │
│                                                          │
│  Step 3: CrossReference                                  │
│    └─ LLM: 交叉验证声明与证据                             │
│                                                          │
│  ┌─────────────────── Parallel ─────────────────────┐    │
│  │ Step 4: CredibilityAssessment                    │    │
│  │   └─ LLM: 综合可信度评分                          │    │
│  │                                                  │    │
│  │ Step 5: HarmfulDetection                         │    │
│  │   ├─ 关键词预筛 (soft gate)                       │    │
│  │   ├─ 命中关键词的分析器 → LLM 调用                 │    │
│  │   ├─ 未命中的分析器 → 返回默认安全结果              │    │
│  │   └─ 5 个分析器并行                               │    │
│  └──────────────────────────────────────────────────┘    │
│                                                          │
│  Step 6: VerdictGeneration                               │
│    ├─ LLM: 生成判决 + 风险等级                            │
│    └─ [可选] Devil's Advocate 对抗验证                    │
│                                                          │
└──────────────────────────────────────────────────────────┘
  │
  ▼
AnalysisResult
  │
  ├──→ Storage.save_analysis()
  ├──→ ReportGenerator.generate()
  └──→ API/UI/CLI 展示
```

### 4.2 LLM 调用优化

| 优化点 | 方法 | 预期效果 |
|--------|------|---------|
| **减少调用次数** | 关键词预筛跳过不相关分析器 | 平均减少 1-2 次 |
| **智能工具选择** | ToolRouter 按内容类型选 4 个工具 | 减少无效搜索结果，降低证据去重开销 |
| **缓存** | 相同声明 24h 内复用结果 | 重复查询秒返回 |
| **并行化** | Step 4+5 并行；5 个分析器并行 | 延迟取最慢的而非总和 |
| **流式输出** | `run_stream()` 逐步推送进度 | 用户感知更快 |

优化后典型调用：**4-6 次 LLM 调用**（vs 现在最少 6 次，最多 10+ 次）

---

## 五、接口设计

### 5.1 REST API

```
POST   /api/v1/rumor/analyze          # 提交分析任务
GET    /api/v1/rumor/status/{task_id}  # 查询进度
GET    /api/v1/rumor/result/{task_id}  # 获取结果
GET    /api/v1/rumor/report/{task_id}  # 下载报告
GET    /api/v1/rumor/history           # 历史记录列表（新增）
GET    /api/v1/rumor/history/{id}      # 历史详情（新增）
DELETE /api/v1/rumor/history/{id}      # 删除记录（新增）
GET    /api/v1/health                  # 健康检查
```

### 5.2 WebSocket（新增，可选）

```
WS  /api/v1/rumor/ws/analyze          # 流式分析（替代轮询 status）
```

推送事件格式：
```json
{"type": "step_start", "step": "evidence_gathering", "progress": 0.28}
{"type": "evidence_found", "source": "piyao", "count": 3}
{"type": "step_done", "step": "evidence_gathering", "progress": 0.42}
{"type": "complete", "result": {...}}
```

### 5.3 Python SDK（内部使用）

```python
from agent import RumorDetectionAgent

agent = RumorDetectionAgent()
result = await agent.analyze("某条待检测信息")

# 流式
async for event in agent.analyze_stream("某条待检测信息"):
    print(event["step"], event["progress"])
```

---

## 六、配置系统设计

### 6.1 环境变量（`.env`）

```bash
# LLM 配置
LLM_PROVIDER=zhipu              # zhipu | openai_compat
ZAI_API_KEY=...
ZAI_MODEL=glm-4-flash
OPENAI_API_KEY=...               # 当 LLM_PROVIDER=openai_compat
OPENAI_BASE_URL=...              # 兼容接口地址
OPENAI_MODEL=deepseek-chat

# 搜索工具
TAVILY_API_KEY=...
NEWSAPI_KEY=...

# 应用
APP_HOST=127.0.0.1
APP_PORT=8000
GRADIO_SERVER_PORT=7860
LOG_LEVEL=INFO

# 管道
MAX_CLAIMS=3
MAX_TOOLS_PER_CLAIM=4
EVIDENCE_TIMEOUT=30
ENABLE_DEVILS_ADVOCATE=true
ENABLE_SELF_CONSISTENCY=false

# 存储
STORAGE_BACKEND=file             # memory | file | sqlite | postgres
STORAGE_PATH=./data
DATABASE_URL=sqlite+aiosqlite:///./data/rumor.db

# 报告
REPORT_OUTPUT_DIR=./reports
FONT_DIR=./fonts
```

### 6.2 管道配置（`pipeline/config.yaml`，可选）

```yaml
pipeline:
  steps:
    - name: claim_extraction
      timeout: 15
    - name: evidence_gathering
      timeout: 30
      parallel_tools: true
      max_tools: 4
    - name: cross_reference
      timeout: 20
    - parallel:
        - name: credibility_assessment
          timeout: 15
        - name: harmful_detection
          timeout: 45
          analyzers:
            - narrative
            - emotional
            - ethnic
            - depth
            - cyberbullying
    - name: verdict
      timeout: 20
      devils_advocate: true
```

---

## 七、分阶段实施计划

### 阶段 0：清理冗余（1 天）

**目标**：消除现有代码中的重复和死代码。

| 操作 | 文件 |
|------|------|
| 删除 | `analysis/claim_extractor.py`、`analysis/cross_referencer.py`、`analysis/credibility_scorer.py`、`analysis/evidence_gatherer.py`、`analysis/verdict_generator.py` |
| 删除 | `api/schemas.py`（已被 `api/store.py` + `api/routes/rumor.py` 替代） |
| 清理 | `.env` 中未使用的 `WEIBO_COOKIE`、`ZHIHU_COOKIE` |
| 清理 | `config/settings.py` 中未使用的 cookie 字段 |

---

### 阶段 1：LLM 抽象层 + 存储层（2-3 天）

**目标**：解耦 LLM 依赖，引入持久化。

1. 创建 `llm/base.py`，定义 `BaseLLMClient` 接口
2. 创建 `llm/zhipu.py`，将 `agent/core.py` 中的 `chat()`/`achat()` 迁移过来
3. 创建 `llm/openai_compat.py`，支持 DeepSeek/Qwen 等
4. 创建 `storage/base.py`、`storage/memory.py`、`storage/file.py`
5. 修改 `api/routes/rumor.py` 使用 storage 接口
6. 修改 `RumorDetectionAgent` 接收 `LLMClient` 实例

---

### 阶段 2：管道可编排化（3-4 天）

**目标**：将 `pipeline.py` 拆分为可插拔步骤。

1. 创建 `pipeline/steps/base.py`（`PipelineStep` 接口 + `PipelineContext`）
2. 将 `pipeline.py` 中每个 `_step_xxx` 方法提取为独立步骤文件
3. 创建 `pipeline/engine.py`（`PipelineEngine`）
4. 创建 `pipeline/config.py`（管道配置）
5. 修改 `RumorDetectionAgent` 使用 `PipelineEngine`
6. 编写单元测试（每步骤可独立测试）

---

### 阶段 3：智能工具路由（2 天）

**目标**：减少工具冗余，提升搜索质量。

1. 创建 `tools/router.py`（`ToolRouter` + 能力标签系统）
2. 为每个工具添加 `capabilities: set[str]` 属性
3. 实现查询类型识别（新闻/社交/一般/知识类）
4. 实现搜索结果去重（URL 去重 + 内容 Jaccard 相似度）
5. 修改 `evidence_gathering` 步骤使用 `ToolRouter`

---

### 阶段 4：提示词模块化 + 报告模板化（2 天）

**目标**：可维护的提示词和报告。

1. 将 `config/prompts.py`（527行）按模块拆分到 `config/prompts/` 目录
2. 将 `report/html_generator.py` 中的内联 HTML 提取为 Jinja2 模板
3. 将 `report/markdown_generator.py` 中的 Markdown 生成改为 Jinja2 模板
4. PDF 报告保留 ReportLab（模板化意义不大）

---

### 阶段 5：增强功能（3-5 天，可选）

| 功能 | 描述 | 优先级 |
|------|------|--------|
| **批量分析** | 支持文件上传（CSV/Excel），批量检测 | P1 |
| **历史记录** | SQLite 存储历史，支持搜索/分页/导出 | P1 |
| **WebSocket** | 流式推送替代轮询 | P2 |
| **多模型对比** | 同一声明用不同 LLM 分析，对比结果 | P2 |
| **置信度校准** | 基于 DevSet 统计各判定类别的准确率 | P3 |
| **实时监控** | 接入 Prometheus + Grafana | P3 |
| **自定义规则** | 用户自定义关键词/规则引擎 | P3 |

---

## 八、与 BettaFish 的集成设计

### 8.1 协同架构

```
┌─────────────────────────────────────────────────────┐
│                    BettaFish 主系统                    │
│                                                     │
│  MindSpider ──→ DB ──→ InsightEngine                │
│                         │                           │
│                         ▼                           │
│               ┌─── News-Agent ───┐                  │
│               │  谣言检测服务      │                  │
│               │  (独立微服务)      │                  │
│               └────────┬────────┘                  │
│                         │                           │
│                         ▼                           │
│               ReportEngine ← 谣言检测报告             │
│                                                     │
└─────────────────────────────────────────────────────┘
```

### 8.2 集成接口

News-Agent 作为 BettaFish 的一个微服务：

```
BettaFish (Flask, 端口 5000)
  │
  ├── POST /api/rumor/analyze
  │     └─ 转发到 News-Agent (FastAPI, 端口 8000)
  │           POST /api/v1/rumor/analyze
  │
  ├── GET /api/rumor/status/{task_id}
  │     └─ 转发到 News-Agent
  │
  └── GET /api/rumor/result/{task_id}
        └─ 转发到 News-Agent，获取结果 + 报告
```

### 8.3 数据共享

- News-Agent 可直接读取 BettaFish 的 PostgreSQL 数据库（MindSpider 爬取的数据）
- InsightEngine 的分析结果可作为 News-Agent 的补充证据源
- ReportEngine 可直接渲染 News-Agent 的分析结果

---

## 九、风险与注意事项

| 风险 | 缓解措施 |
|------|---------|
| LLM API 限流 | 已有 tenacity 重试；增加请求队列 + 令牌桶限流 |
| 百度反爬 | 增加请求间隔随机化（2-5s）；优先使用 API 工具 |
| 中文编码 | 全链路 UTF-8；PDF 字体 fallback 链 |
| 结果不稳定 | Self-consistency 投票 + Devil's Advocate 对抗验证 |
| 单点故障 | 无状态设计，可横向扩展多实例 |

---

## 十、目录结构对比

| 现状 | 目标 | 变化 |
|------|------|------|
| `agent/core.py` (168行) | `llm/` + `pipeline/engine.py` | 拆分为 LLM 层 + 管道引擎 |
| `agent/pipeline.py` (405行) | `pipeline/steps/` (6个文件) | 按步骤拆分 |
| `agent/state.py` (148行) | `models/` (4个文件) | 按领域拆分 |
| `analysis/` (5个冗余+5个有效) | `analyzers/` (5个有效) | 删除冗余，重命名 |
| `config/prompts.py` (527行) | `config/prompts/` (7个文件) | 按模块拆分 |
| `tools/` (9个工具) | `tools/` + `tools/router.py` | 增加路由层 |
| 无存储 | `storage/` | 新增 |
| `report/` | `reports/` + 模板文件 | 模板化 |
| `api/store.py` (内存dict) | `storage/` 接口 | 持久化 |
