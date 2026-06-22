# 智舆哨兵 Risk Sentinel — 项目综述

> 版本 v1.0 / 2026-06-22  
> 基于 `后端接入说明.md`、`总体流程概述.md`、源码目录结构整理

---

## 一、项目定位

**智舆哨兵（Risk Sentinel）** 是基于开源顶流舆情系统 **微舆（BettaFish）** 的架构级扩展项目。核心逻辑为「无风险不打扰，有风险必预警、全溯源、可处置」，解决传统舆情系统"只看热度不看风险、只做采集不做管控、只出数据不出决策"的核心痛点。

项目由两大子系统组成，未来将整合到一个更大的系统中：

| 系统 | 标识 | 端口 | 定位 |
|------|------|------|------|
| **A · 智舆哨兵 Risk Sentinel** | risk-sentinel | **5055** | 风险检测与态势大屏（2D ECharts 仪表盘） |
| **B · MAC-POSAIS 3D 态势穹顶** | poiss-3d | **5124** | 3D 态势推演大屏（Three.js 穹顶星云） |

---

## 二、目录结构总览

```
edition1/
├── bettaFish_all/                          # 【核心】微舆多智能体舆情分析系统
│   ├── app.py                              # Flask 主应用入口（端口 5000）
│   ├── config.py                           # 全局配置
│   ├── .env.example                        # 环境变量模板
│   ├── requirements.txt                    # Python 依赖
│   ├── docker-compose.yml                  # Docker 编排
│   │
│   ├── QueryEngine/                        # ① 国内外新闻广度搜索 Agent
│   │   ├── agent.py                        # Agent 主逻辑
│   │   ├── tools/                          # 国内外搜索工具集
│   │   ├── nodes/                          # 搜索/格式化/总结处理节点
│   │   ├── llms/                           # LLM 接口封装（OpenAI 兼容）
│   │   ├── prompts/                        # 提示词模板
│   │   └── utils/config.py                 # 独立配置
│   │
│   ├── MediaEngine/                        # ② 多模态理解 Agent（视频/图片）
│   │   ├── agent.py                        # 多模态分析主逻辑
│   │   ├── tools/                          # 多模态搜索工具集
│   │   ├── nodes/                          # 处理节点
│   │   └── utils/config.py                 # 独立配置
│   │
│   ├── InsightEngine/                      # ③ 私有数据库挖掘 Agent
│   │   ├── agent.py                        # 数据库查询与分析主逻辑
│   │   ├── tools/                          # 关键词优化/搜索/情感分析
│   │   │   ├── keyword_optimizer.py        # Qwen 关键词优化中间件
│   │   │   ├── search.py                   # 数据库操作工具
│   │   │   └── sentiment_analyzer.py       # 情感分析集成
│   │   ├── utils/db.py                     # SQLAlchemy 异步引擎
│   │   └── utils/config.py                 # 独立配置
│   │
│   ├── ReportEngine/                       # ④ 多轮报告生成 Agent
│   │   ├── agent.py                        # 总调度器（模板→布局→章节→渲染）
│   │   ├── flask_interface.py              # Flask/SSE 流式接口
│   │   ├── core/                           # 模板解析/章节存储/文档装订
│   │   ├── ir/                             # 报告中间表示（IR）Schema 与校验
│   │   ├── nodes/                          # 全流程推理节点（5 个）
│   │   ├── renderers/                      # HTML/PDF/Markdown 渲染器
│   │   └── report_template/                # Markdown 报告模板库
│   │
│   ├── ForumEngine/                        # ⑤ 论坛引擎（Agent 辩论协作机制）
│   │   ├── monitor.py                      # 日志监控与论坛管理
│   │   └── llm_host.py                     # 论坛主持人 LLM
│   │
│   ├── MindSpider/                         # ⑥ 社交媒体爬虫系统
│   │   ├── main.py                         # 爬虫主入口
│   │   ├── BroadTopicExtraction/           # 话题提取
│   │   ├── DeepSentimentCrawling/          # 深度舆情爬取
│   │   │   └── MediaCrawler/               # 多平台爬虫核心（微博/抖音/B站/小红书/快手/知乎/贴吧）
│   │   ├── webapp/                         # Flask Web 管理界面（端口 5001）
│   │   │   ├── run.py                      # Web 服务入口
│   │   │   └── celery_app.py               # Celery 异步任务队列
│   │   ├── frontend/                       # Vue.js 爬虫管理前端
│   │   └── schema/                         # 数据库表结构（SQL + SQLAlchemy ORM）
│   │
│   ├── RiskDetectionEngine/                # 【自研】风险检测引擎（核心创新）
│   │   ├── demo_server.py                  # 独立启动入口（端口 5055）
│   │   ├── flask_interface.py              # Flask Blueprint `/api/risk`
│   │   ├── event_report_agent.py           # 事件研判 Agent（round 0-5）
│   │   ├── governance_agent.py             # 治理增强 Agent（round 6-10）
│   │   ├── masking.py                      # 敏感数据脱敏
│   │   ├── agent.py                        # 检测 Agent 核心
│   │   ├── templates/                      # Jinja2 大屏模板
│   │   ├── static/                         # 静态资源（JS/CSS/图片）
│   │   │   └── js/risk_detection.js        # 风险检测前端逻辑
│   │   └── docs/                           # 设计文档
│   │       ├── risk-sentinel-dashboard-design.md
│   │       ├── risk-sentinel-dashboard-mvp.md
│   │       └── 前端接入字段表.md
│   │
│   ├── SentimentAnalysisModel/             # 情感分析模型集合
│   │   ├── WeiboSentiment_Finetuned/       # BERT/GPT-2 LoRA 微调
│   │   ├── WeiboMultilingualSentiment/     # 多语言情感分析
│   │   ├── WeiboSentiment_SmallQwen/       # 小参数 Qwen3 微调
│   │   └── WeiboSentiment_MachineLearning/ # 传统机器学习（SVM 等）
│   │
│   ├── SingleEngineApp/                    # 单独 Agent 的 Streamlit 应用
│   │   ├── query_engine_streamlit_app.py   # → 端口 8503
│   │   ├── media_engine_streamlit_app.py   # → 端口 8502
│   │   └── insight_engine_streamlit_app.py # → 端口 8501
│   │
│   ├── templates/index.html                # 主界面（Flask 前端）
│   ├── static/                             # 静态资源
│   ├── final_reports/                      # 生成的报告文件
│   ├── logs/                               # 运行日志
│   ├── tests/                              # 单元测试/集成测试
│   ├── utils/                              # 通用工具（forum_reader, retry_helper 等）
│   ├── docs/superpowers/                   # 系统规格与计划文档
│   └── History/                            # 历史运行数据
│
├── news-agent/                             # 【附加】新闻 Agent 模块
│   ├── run.py                              # 启动入口
│   ├── run_web.bat                         # Windows 启动脚本
│   ├── requirements.txt                    # 独立依赖
│   ├── agent/                              # Agent 逻辑
│   ├── api/                                # API 接口
│   ├── cli/                                # 命令行接口
│   ├── config/                             # 配置
│   ├── ui/                                 # 界面
│   ├── report/                             # 报告
│   ├── tools/                              # 工具集
│   └── analysis/                           # 分析模块
│
├── 后端接入说明.md                          # ★ 前后端对接权威契约（本文档源）
├── 总体流程概述.md                          # ★ 全流程 9 阶段完整设计
├── 初步设计思路.md                          # 竞赛级设计思路
├── bettafish-split-plan.md                 # 模块拆分计划
├── news-agent-design.md                    # News Agent 设计文档
├── decision-mirofish-integration-plan.md   # MiroFish 决策集成方案
├── implementation-plan.md                  # 实施计划
│
├── bettafish各模块解释/                     # 微舆各模块解构文档
│   ├── 2026-05-02-three-engines-deconstruction.md    # 三引擎解构
│   ├── 2026-05-02-forumengine-deconstruction.md      # ForumEngine 解构
│   ├── 2026-05-02-mindspider-reportengine-deconstruction.md # 爬虫+报告解构
│   └── frontend-integration-plan.md                  # 前端集成方案
│
├── 前端skills/
│   └── frontend-design-system.md            # 赛博朋克暗色主题设计系统
│
└── saved_data/                              # 持久化数据
```

---

## 三、核心技术栈

### 3.1 后端技术

| 技术 | 用途 |
|------|------|
| **Python 3.9+** | 主语言 |
| **Flask** | 主应用框架 + Blueprint 路由 |
| **Streamlit** | Agent 独立调试界面 |
| **SQLAlchemy + PostgreSQL/MySQL** | 舆情数据持久化 |
| **Redis + Celery** | 异步爬虫任务队列 |
| **Neo4j + Graphiti** | 知识图谱存储（POISS 3D） |
| **Playwright** | 浏览器自动化爬虫 |
| **WeasyPrint** | PDF 报告导出 |
| **ECharts（pyecharts）** | 报告图表生成 |

### 3.2 AI/ML 技术

| 技术 | 用途 |
|------|------|
| **OpenAI 兼容 LLM** | 多 Agent 推理（可接 DeepSeek/Kimi/Qwen/Gemini 等） |
| **RoBERTa** | 谣言语义检测 |
| **BERT-BiLSTM-CRF** | 网络暴力上下文检测 |
| **Qwen3 微调** | 情感分析（小参数模型） |
| **LoRA 微调** | 高效模型适配 |
| **Agents 论坛协作** | 多 Agent 辩论共识机制 |

### 3.3 前端技术

| 技术 | 用途 |
|------|------|
| **Vue3 + Vite** | MindSpider 管理前端 |
| **Vue3 + Three.js** | POISS 3D 态势穹顶 |
| **原生 JS + ECharts** | Risk Sentinel 2D 仪表盘 |
| **Jinja2** | Flask 模板渲染 |
| **赛博朋克暗色主题** | 全局设计系统 |

---

## 四、端口与服务映射

```
┌──────────────────────────────────────────────────────────────────┐
│                        外部系统集成入口                             │
├──────────────┬──────────────┬────────────────────────────────────┤
│ 5000         │ Flask 主应用  │ 微舆主界面 + ReportEngine SSE      │
│ 5001         │ MindSpider   │ 爬虫管理 Web 界面                   │
│ 5055 ★       │ Risk Sentinel│ 风险检测大屏 + API（子系统 A）       │
│ 5124 ★       │ POISS 3D     │ 3D 态势穹顶 + API（子系统 B）       │
│ 8501         │ InsightEngine│ 单独 Agent Streamlit 界面           │
│ 8502         │ MediaEngine  │ 单独 Agent Streamlit 界面           │
│ 8503         │ QueryEngine  │ 单独 Agent Streamlit 界面           │
│ 5432         │ PostgreSQL   │ 数据库                              │
│ 6379         │ Redis        │ Celery 消息代理                      │
└──────────────┴──────────────┴────────────────────────────────────┘
```

---

## 五、两个子系统的 API 契约摘要

### 5.1 智舆哨兵 Risk Sentinel（端口 5055）

**路径前缀**: `/api/risk`  
**统一信封**: `{code, message, data}`（`code===200` 为成功）  
**SSE 格式**: `text/event-stream`，每事件 `data: <单行JSON>\n\n`

| 方法 | 路径 | 模式 | 用途 |
|------|------|------|------|
| POST | `/demo-analyze` | REST | 单条四维检测（核心） |
| POST | `/event-report/stream` | **SSE** | 事件研判 round 0-5 |
| POST | `/governance-package/stream` | **SSE** | 治理增强 round 6-10 |
| GET | `/data-counts` | 轮询 30s | 7 平台数据量 |
| GET | `/platforms` | REST | 平台 Cookie 状态 |
| POST | `/crawl` | REST | 启动采集 |
| GET | `/crawl/status` | 轮询 2s | 采集进度 |
| POST | `/export-report` | REST | 导出报告 |
| GET | `/dashboard` | 页面 | 大屏入口 |

**核心 JSON Schema**（简要）:
```
POST /demo-analyze → {code:200, data:{
  task: "task-xxx",
  results: [{overall_harmfulness, verdict, risk_tags[], 
    rumor_confidence, cyberbullying_confidence, 
    improper_confidence, privacy_leak_confidence,
    fusion_detail:{engine_scores:{...}},
    workflow_trace:[...], rumor_detail:{lv1-4}, ...}],
  decision: {risk_level_cn, risk_color, rule_matched, suggestions[]}
}}
```

**SSE 串联**: `/event-report/stream` 的 `report.data` + `/demo-analyze` 的 `data` 必须**原样**传给 `/governance-package/stream`。

### 5.2 MAC-POSAIS 3D 态势穹顶（端口 5124）

**API 分组**: `/api/graph`, `/api/simulation`, `/api/deduction`, `/api/dg`, `/api/bridge`（120+ 端点）  
**关键踩坑**: `DGAPI` 和 `graphApi` 返回**原始 JSON（无 .data）**；`API`（simApi）返回 `{success, data}` 需取 `.data`。

**核心端点**:

| 分组 | 代表端点 | 返回要点 |
|------|----------|----------|
| DG 决策 | `GET /api/dg/session/<sid>/detail` | `{info, assessment{comprehensive_risk_score, risk_level:1-5}, strategies}` |
| DG 决策 | `GET /api/dg/session/<sid>/risk/decomposition` | `{dimensions{对象,用Object.values()遍历}, final_score}` |
| 图谱 | `GET /api/graph/data/<graph_id>` | `{nodes[{id,label,type,degree,risk}], edges[{source,target,valid_at,invalid_at}]}` |
| 仿真 | `GET /api/simulation/<simId>/status` | `{success, data:{runner_status, current_round, total_rounds, ...}}` |

---

## 六、全流程闭环（9 阶段）

```
用户提交任务 → 中枢调度启动 → 全域数据采集 → 多模态内容解析 
  → 三重风险并行检测 → 多智能体交叉验证 → 风险等级智能决策 
  → 分级报告生成 → 全流程可视化呈现 → 模型迭代优化闭环
```

对应微舆 6 大原生模块 + 自研 RiskDetectionEngine 的融合架构。

---

## 七、关键设计决策

1. **增强而非替换**: 后端原则上零改动，前端复用现有接口。两个系统分别在端口 5055 和 5124 独立运行，通过 REST + SSE 与外部主系统对接。

2. **适配层模式**: 每个子系统在各自前端实现 `backend.js` 适配层（mock ↔ real 切换），场景代码零改动即可接入真实后端。

3. **命名不一致容忍**: `improper_confidence`（顶级）与 `improper_speech`（嵌套键）存在历史命名差异，前端统一从 `fusion_detail.engine_scores` 取值规避。

4. **双时态图谱**: 知识图谱边支持 `valid_at` / `invalid_at` / `expired_at` 三时间字段，驱动星云边按时间褪色/激活。

5. **5 维风险评估维度**: 传播范围（max 10）/ 传播速度（max 5）/ 内容敏感性（max 10）/ 社会影响（max 10）/ 潜在危害（max 5），辐条长度须 `final_score/max` 归一。

---

## 八、与外部系统的对接边界

当本项目作为子系统整合到更大的系统时：

- **Risk Sentinel（5055）** 对外暴露完整的 REST + SSE API，外部系统可通过 `/api/risk/*` 路径调用风险检测、事件研判、治理增强等全部功能。
- **POISS 3D（5124）** 对外暴露 DG 决策、知识图谱、仿真推演 API，外部系统可驱动 3D 态势大屏。
- 两个系统独立部署、独立端口、独立前端，外部系统通过 iframe 嵌入或路由代理实现整合。
- 数据库层共享 PostgreSQL + Redis，MindSpider 爬虫为两系统提供统一的数据源。
