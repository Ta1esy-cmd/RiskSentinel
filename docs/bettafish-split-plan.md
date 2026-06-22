# BettaFish 项目拆分思路

## 一、项目现状总览

BettaFish（微舆）是一个多 Agent 公共舆情分析系统，当前以**单体架构**形式存在，所有模块共用一个仓库、一个 `app.py` 入口、一个 `.env` 配置文件。

### 当前架构

```
app.py (Flask 主应用, 端口 5000)
  ├── MindSpider/          → 数据采集引擎（爬取13+平台）
  ├── InsightEngine/       → 数据库情感分析 Agent（端口 8501 Streamlit）
  ├── MediaEngine/         → 多模态网络搜索 Agent（端口 8502 Streamlit）
  ├── QueryEngine/         → 深度新闻调查 Agent（端口 8503 Streamlit）
  ├── ForumEngine/         → 论坛模拟引擎（后台线程，监听日志）
  ├── ReportEngine/        → 报告生成引擎（Flask Blueprint）
  ├── SentimentAnalysisModel/ → 情感分析模型
  ├── SingleEngineApp/     → 3个 Streamlit UI
  ├── History/             → 会话历史管理
  ├── utils/               → 共享工具
  ├── config.py            → 全局配置（pydantic-settings）
  └── templates/           → Flask 前端模板
```

### 问题总结

| 问题 | 表现 |
|------|------|
| 代码大量重复 | InsightEngine/MediaEngine/QueryEngine 共享相同 Node 管道结构，重复实现 |
| 强耦合 | ForumEngine 通过文件轮询监听日志；Agent 间通过 `forum.log` 文件通信 |
| 配置膨胀 | 单个 `.env` 管理 7+ 个不同 LLM Agent 的配置，共 30+ 个环境变量 |
| 混合 UI 框架 | Flask (端口 5000) + 3 个独立 Streamlit (端口 8501/8502/8503) |
| 启动复杂 | `app.py` 用 subprocess 启动 Streamlit 子进程，进程管理脆弱 |
| 无法独立部署 | 所有模块必须一起启动，无法单独运行某个 Agent |

---

## 二、模块职责与边界定义

### 2.1 MindSpider — 数据采集层

**职责**：从 13+ 新闻聚合源和 7 个社交媒体平台采集数据，存入数据库。

**核心文件**：
- `BroadTopicExtraction/` — 新闻采集 + LLM 关键词提取
- `DeepSentimentCrawling/` — Playwright 驱动的平台爬虫（含 MediaCrawler 子模块）
- `schema/` — 数据库模型定义（`daily_topics`、`crawling_tasks` 及 21 个平台数据表）

**外部依赖**：PostgreSQL、DeepSeek LLM、Playwright、Redis

**拆分方向**：独立为 **数据采集微服务**，提供 REST API 供其他模块调用。

---

### 2.2 三大分析引擎 — 分析层

**共同架构（共享 Node 管道）**：

```
ReportStructureNode → [FirstSearchNode → execute_search → FirstSummaryNode → (反思循环)] × N → ReportFormattingNode
```

**差异点**：

| 维度 | InsightEngine | MediaEngine | QueryEngine |
|------|--------------|-------------|-------------|
| 数据源 | 本地数据库 SQL 查询 | Bocha/Anspire 外部搜索 API | Tavily 新闻搜索 API |
| 特有功能 | 关键词优化 + 聚类采样 + 情感分析 | 多模态结果（图片/结构化卡片） | 事实核查、按日期搜索 |
| LLM 配置 | INSIGHT_ENGINE_* | MEDIA_ENGINE_* | QUERY_ENGINE_* |
| 独有工具 | MediaCrawlerDB, KeywordOptimizer, SentimentAnalyzer | BochaMultimodalSearch, AnspireAISearch | TavilyNewsAgency |

**拆分方向**：提取共享管道为 `ResearchAgentCore` 基类库，每个引擎变为配置+工具插件。

---

### 2.3 ForumEngine — 论坛模拟层

**职责**：监听三个分析引擎的日志文件，模拟"圆桌论坛"讨论，由 LLM Host 生成综合分析。

**当前实现**：
- `LogMonitor` — 每秒轮询 3 个日志文件，解析 `SummaryNode` 输出
- `ForumHost` — 累积 5 条 Agent 发言后触发 LLM 生成主持词
- 反馈循环：Host 主持词写入 `forum.log` → 其他引擎的 `SummaryNode` 通过 `utils/forum_reader` 读取

**痛点**：文件轮询延迟高、无持久化、硬编码参数

**拆分方向**：改为 **事件驱动** 模式（消息队列/WebSocket），独立为事件编排服务。

---

### 2.4 ReportEngine — 报告生成层

**职责**：接收三大引擎的 Markdown 报告 + 论坛日志，经 5 节点管道生成结构化 HTML/PDF 报告。

**管道节点**：
1. TemplateSelectionNode — 选择模板
2. DocumentLayoutNode — 设计布局
3. WordBudgetNode — 字数预算
4. ChapterGenerationNode — 流式生成章节 JSON IR
5. 渲染 — IR → HTML/PDF/Markdown

**外部依赖**：Gemini LLM（推荐）、WeasyPrint（PDF）

**拆分方向**：已经是相对独立的 Flask Blueprint，可快速独立为微服务。

---

### 2.5 辅助模块

| 模块 | 职责 | 拆分建议 |
|------|------|----------|
| `SentimentAnalysisModel/` | 预训练情感分析模型 | 作为独立 Python 包 |
| `SingleEngineApp/` | 3 个 Streamlit UI | 统一为单一前端应用 |
| `History/` | 会话历史管理 | 合入各引擎的状态管理 |
| `utils/` | 共享工具（retry、forum_reader） | 提取为共享库 |
| `config.py` | 全局 pydantic-settings | 拆分为各服务独立配置 |

---

## 三、推荐拆分方案

### 方案：分层微服务 + 共享核心库

```
bettafish/
├── libs/                          # 共享库层
│   ├── research-core/             # 分析引擎共享管道
│   │   ├── nodes/                 # BaseNode, StateMutationNode 管道抽象
│   │   ├── state/                 # Search, Research, State 数据模型
│   │   ├── llm/                   # LLMClient 通用客户端
│   │   ├── search/                # 搜索工具接口 + 实现
│   │   │   ├── base.py            # SearchTool 抽象接口
│   │   │   ├── db_search.py       # MediaCrawlerDB（原 InsightEngine）
│   │   │   ├── bocha_search.py    # BochaMultimodalSearch（原 MediaEngine）
│   │   │   ├── anspire_search.py  # AnspireAISearch（原 MediaEngine）
│   │   │   └── tavily_search.py   # TavilyNewsAgency（原 QueryEngine）
│   │   ├── prompts/               # 提示词模板基类
│   │   └── text_processing/       # 文本处理工具
│   ├── sentiment/                 # 情感分析模块
│   │   ├── analyzer.py            # SentimentAnalyzer
│   │   └── models/                # 预训练模型权重
│   ├── common-utils/              # 通用工具
│   │   ├── retry.py               # 重试装饰器
│   │   ├── config_base.py         # 配置基类
│   │   └── db.py                  # 数据库访问层
│   └── forum-protocol/            # 论坛通信协议
│       ├── events.py              # 事件定义（替代文件轮询）
│       └── bus.py                 # 事件总线接口
│
├── services/                      # 服务层（可独立部署）
│   ├── crawler/                   # 数据采集服务（原 MindSpider）
│   │   ├── api/                   # REST API
│   │   ├── broad_extraction/      # 新闻采集 + 关键词提取
│   │   ├── deep_crawling/         # 平台深度爬取
│   │   └── config.py              # 独立配置
│   │
│   ├── insight-agent/             # 数据库分析 Agent
│   │   ├── agent.py               # 继承 research-core 管道
│   │   ├── tools/                 # 专有工具（KeywordOptimizer 等）
│   │   ├── prompts/               # 专有提示词
│   │   └── config.py
│   │
│   ├── media-agent/               # 网络搜索 Agent
│   │   ├── agent.py
│   │   ├── tools/                 # Bocha/Anspire 搜索
│   │   ├── prompts/
│   │   └── config.py
│   │
│   ├── query-agent/               # 新闻调查 Agent
│   │   ├── agent.py
│   │   ├── tools/                 # Tavily 搜索
│   │   ├── prompts/
│   │   └── config.py
│   │
│   ├── forum/                     # 论坛编排服务
│   │   ├── monitor.py             # 改为事件驱动
│   │   ├── host.py                # LLM Host
│   │   └── config.py
│   │
│   ├── report/                    # 报告生成服务
│   │   ├── pipeline/              # 5 节点管道
│   │   ├── ir/                    # 中间表示层
│   │   ├── renderers/             # HTML/PDF/Markdown 渲染
│   │   ├── api/                   # Flask/FastAPI 接口
│   │   └── config.py
│   │
│   └── gateway/                   # API 网关 + 前端
│       ├── api/                   # 统一入口 API
│       ├── web/                   # 统一前端（替代 Flask+Streamlit 混合）
│       └── config.py
│
├── docker/                        # 部署配置
│   ├── docker-compose.yml
│   ├── docker-compose.dev.yml
│   └── Dockerfile.*
│
└── README.md
```

---

## 四、拆分步骤（建议顺序）

### 阶段 1：提取共享库（低风险，高收益）

**目标**：消除三大引擎的代码重复。

1. **创建 `libs/research-core/`**
   - 从 InsightEngine 提取 `nodes/base_node.py`、`state/state.py` 作为基类
   - 提取 `llms/base.py` 为通用 LLM 客户端
   - 提取 `utils/text_processing.py` 为共享文本处理工具
   - 定义 `SearchTool` 抽象接口，各引擎的搜索工具实现该接口

2. **重构三大引擎**
   - InsightEngine、MediaEngine、QueryEngine 各自保留 `agent.py`、`tools/`、`prompts/`、`config.py`
   - `agent.py` 继承 `research-core` 的 `DeepSearchAgent` 基类
   - 通过配置注入不同的搜索工具和 LLM 参数

3. **验证**：确保三个 Agent 功能不变

**预估工作量**：3-5 天

---

### 阶段 2：独立数据采集服务

**目标**：MindSpider 可独立部署和运行。

1. **拆分 MindSpider**
   - 独立仓库或独立目录，自带 `config.py` 和 `requirements.txt`
   - 提供 REST API（任务 CRUD、状态查询、SSE 流）
   - 数据库 Schema 独立管理

2. **定义数据接口**
   - 其他服务通过 REST API 而非直接读数据库获取数据
   - 保留直接 SQL 查询选项（InsightEngine 性能需要）

**预估工作量**：2-3 天

---

### 阶段 3：ForumEngine 事件化改造

**目标**：消除文件轮询，改为事件驱动。

1. **定义事件协议**
   - `AgentSummaryEvent`：Agent 完成摘要时发布
   - `HostSpeechEvent`：Host 生成主持词后发布
   - 使用 Redis Pub/Sub 或 Python `asyncio.Queue` 实现

2. **改造 Agent 集成**
   - 各引擎的 `SummaryNode` 完成后发布事件（替代写日志文件）
   - ForumEngine 订阅事件（替代轮询文件）
   - `forum_reader` 改为从事件队列读取

**预估工作量**：2-3 天

---

### 阶段 4：统一前端

**目标**：替代 Flask + 3 Streamlit 的混合 UI。

1. **方案选择**
   - **方案 A**：统一为 Vue/React 前端 + FastAPI 后端（推荐）
   - **方案 B**：统一为 Streamlit 应用（快速方案）

2. **Gateway 服务**
   - API 网关统一代理所有后端服务
   - WebSocket 替代 Socket.IO 实时推送

**预估工作量**：5-7 天

---

### 阶段 5：容器化部署

**目标**：每个服务独立 Docker 镜像，docker-compose 编排。

1. 每个服务独立 Dockerfile
2. docker-compose.yml 编排所有服务 + PostgreSQL + Redis
3. 健康检查、日志聚合、服务发现

**预估工作量**：2-3 天

---

## 五、关键依赖关系图

```
┌─────────────┐
│   Gateway    │ ← 用户入口
│  (前端+API)  │
└──────┬───────┘
       │
       ├──→ ┌──────────────┐     ┌─────────────┐
       │    │  Crawler     │────→│ PostgreSQL   │
       │    │  (MindSpider)│     │   数据库      │
       │    └──────────────┘     └──────┬───────┘
       │                                │
       ├──→ ┌──────────────┐           │
       │    │ Insight      │───────────┘ (SQL 查询)
       │    │ Agent        │
       │    └──────┬───────┘
       │           │ 事件
       ├──→ ┌──────┴───────┐
       │    │   Forum      │ ← 事件驱动
       │    │   Engine     │
       │    └──────┬───────┘
       │           │ 事件
       ├──→ ┌──────┴───────┐
       │    │   Media      │ → Bocha/Anspire API
       │    │   Agent      │
       │    └──────────────┘
       │
       ├──→ ┌──────────────┐
       │    │   Query      │ → Tavily API
       │    │   Agent      │
       │    └──────────────┘
       │
       └──→ ┌──────────────┐
            │   Report     │ ← 读取各引擎报告
            │   Engine     │ → PDF/HTML 输出
            └──────────────┘
```

---

## 六、优先级建议

| 优先级 | 任务 | 理由 |
|--------|------|------|
| **P0** | 阶段 1：提取 research-core | 消除大量重复代码，降低维护成本 |
| **P1** | 阶段 3：ForumEngine 事件化 | 解决最严重的架构问题（文件轮询） |
| **P1** | 阶段 2：独立 Crawler | 数据采集是最独立的服务，风险最低 |
| **P2** | 阶段 4：统一前端 | 改善用户体验，但非紧急 |
| **P3** | 阶段 5：容器化部署 | 最终目标，可在以上步骤完成后执行 |

---

## 七、风险与注意事项

1. **InsightEngine 对数据库的直接依赖**：它通过 SQL LIKE 查询直接读 21 张表，拆分后需要决定是保留直接数据库访问还是通过 API 间接访问（后者有性能损失）。

2. **ForumEngine 反馈循环**：Host 主持词会反馈给 Media/Query Agent 影响后续分析，事件化改造时必须保留这个循环。

3. **状态管理**：每个 Agent 都支持检查点/恢复（通过 JSON 状态文件），拆分时需要保持这个能力。

4. **LLM 配置复杂度**：当前 7 个 LLM 配置（含 3 个跨引擎救援配置），拆分后每个服务独立管理自己的配置会更清晰。

5. **Streamlit 依赖**：三个 Streamlit 应用深度绑定了 Streamlit 框架，统一前端时需要全部重写。
