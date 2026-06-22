# MindSpider 独立 Web 应用设计规格

**日期**: 2026-04-17
**状态**: 待评审
**范围**: 将 MindSpider 从纯 CLI 工具改造为独立 Web 应用，作为通用信息采集平台

---

## 1. 背景与目标

### 现状

MindSpider 是 BettaFish 舆情分析系统的爬虫模块，目前为纯 CLI 工具：
- 只能通过命令行 `python MindSpider/main.py --complete` 手动运行
- 支持 7 个社交媒体平台的搜索爬取（B站/抖音/快手/小红书/微博/贴吧/知乎）
- 数据写入 MySQL，InsightEngine 直接读库
- Web 系统（BettaFish）仅调用 `initialize_database()` 建表，无法触发爬取

### 目标

将 MindSpider 改造为独立 Web 应用，提供：
1. **三个纵向检测 Agent**：舆情检测、谣言检测、网络暴力检测
2. **横向数据管理**：前端浏览/搜索/筛选已爬取数据，按平台/主题/情绪标签多维查看
3. **灵活爬取控制**：一键全量爬取 / 逐平台定点爬取，支持扫码登录和 Cookie 复用
4. **数据导出接口**：JSON API + CSV/Excel，供其他子系统（如 BettaFish）接入
5. **NLP 情绪分析**：对爬取内容自动标注情绪/语气标签，分阶段从 LLM few-shot 演进到微调模型

---

## 2. 架构

### 技术栈

| 层 | 技术选型 |
|---|---|
| 前端 | Vue 3 + Vite + Pinia + Vue Router |
| 后端 | Flask (REST API + SSE) |
| 任务队列 | Celery + Redis |
| 数据库 | MySQL (与 BettaFish 共享) |
| 爬虫引擎 | 复用现有 MindSpider 模块 (DeepSentimentCrawling) |
| NLP 分析 | Phase 1: DeepSeek/Qwen LLM few-shot → Phase 2: MacBERT 微调 |

### 架构图

```
Vue 3 + Vite 前端 (开发 :5173, 生产由 Flask 托管)
         |
         v  REST API + SSE
Flask 主服务 (端口 8080)
  ├── REST API：任务管理、数据查询、导出
  ├── SSE：实时进度推送
  └── 任务分发：发送爬取任务到 Celery 队列
         |
         v  Redis 消息队列
Celery Worker (独立进程)
  ├── 爬取引擎 (调用 MindSpider 现有模块)
  ├── Cookie 管理器
  ├── 智能去重 / 增量爬取调度器
  └── NLP 分析 (LLM few-shot 标注)
         |
         v
MySQL (共享数据库)
  ├── MindSpider 原有表 (bilibili_video, xhs_note 等)
  ├── 新增任务管理表 (crawl_tasks, crawl_subtasks)
  ├── 新增登录态表 (platform_sessions)
  └── 新增数据标注表 (content_task_relations)
         |
         v  共享数据库 + REST API
BettaFish InsightEngine (直接读库)
```

### 端口分配

| 服务 | 端口 |
|---|---|
| Vue 开发服务器 | 5173 (仅开发) |
| MindSpider Flask | 8080 |
| Redis | 6379 |
| MySQL | 3306 |

---

## 3. 项目结构

```
MindSpider/
├── frontend/                    # Vue 3 + Vite 前端
│   ├── src/
│   │   ├── views/               # 页面组件
│   │   │   ├── Dashboard.vue    # 首页概览
│   │   │   ├── TaskCreate.vue   # 创建爬取任务
│   │   │   ├── TaskMonitor.vue  # 任务监控（实时进度）
│   │   │   ├── DataBrowser.vue  # 数据浏览与搜索
│   │   │   ├── LoginManager.vue # 平台登录管理
│   │   │   └── Export.vue       # 数据导出
│   │   ├── components/          # 通用组件
│   │   │   ├── PlatformIcon.vue # 平台图标
│   │   │   ├── TagBadge.vue     # 情绪标签徽章
│   │   │   ├── ProgressCard.vue # 任务进度卡片
│   │   │   └── FilterPanel.vue  # 筛选面板
│   │   ├── api/                 # API 调用封装 (axios)
│   │   │   ├── tasks.js
│   │   │   ├── data.js
│   │   │   ├── auth.js
│   │   │   └── export.js
│   │   ├── stores/              # Pinia 状态管理
│   │   │   ├── task.js
│   │   │   └── filter.js
│   │   ├── router/
│   │   │   └── index.js
│   │   ├── App.vue
│   │   └── main.js
│   ├── package.json
│   ├── vite.config.ts           # 开发代理 → Flask:8080
│   └── dist/                    # 构建输出 (生产部署)
│
├── webapp/                      # Flask 后端
│   ├── app.py                   # Flask 主入口
│   ├── celery_app.py            # Celery 实例定义
│   ├── celery_config.py         # Celery 配置
│   ├── config.py                # Flask 应用配置
│   ├── api/                     # REST API 蓝图
│   │   ├── __init__.py
│   │   ├── tasks.py             # 任务管理接口
│   │   ├── data.py              # 数据查询接口
│   │   ├── auth.py              # 登录管理接口
│   │   └── export.py            # 导出接口
│   ├── tasks/                   # Celery 任务定义
│   │   ├── __init__.py
│   │   ├── crawl_task.py        # 主爬取任务（调度器）
│   │   ├── crawl_subtask.py     # 平台子任务
│   │   ├── analyze_task.py      # NLP 分析任务
│   │   └── export_task.py       # 导出任务
│   ├── services/                # 业务逻辑层
│   │   ├── __init__.py
│   │   ├── cookie_manager.py    # Cookie 持久化管理
│   │   ├── crawl_engine.py      # 爬取引擎封装（调用 MindSpider 模块）
│   │   ├── keyword_builder.py   # 关键词构造（按 agent 类型）
│   │   ├── dedup.py             # URL/关键词去重
│   │   └── nlp_analyzer.py      # NLP 分析（LLM few-shot 标注）
│   └── models/                  # SQLAlchemy 模型
│       ├── __init__.py
│       ├── task.py              # crawl_tasks / crawl_subtasks
│       ├── session.py           # platform_sessions
│       └── relation.py          # content_task_relations
│
├── schema/                      # 数据库 Schema (已有)
├── BroadTopicExtraction/        # 广度主题提取 (已有，保留)
├── DeepSentimentCrawling/       # 深度爬取 (已有，被 webapp 调用)
├── config.py                    # 全局配置 (已有)
└── main.py                      # 原 CLI 入口 (保留，兼容旧用法)
```

---

## 4. 数据库 Schema

### 4.1 爬取任务管理

```sql
-- 爬取主任务
CREATE TABLE crawl_tasks (
    id              BIGINT AUTO_INCREMENT PRIMARY KEY,
    task_id         VARCHAR(64) UNIQUE NOT NULL,
    topic           VARCHAR(200) NOT NULL,
    agent_type      VARCHAR(32) NOT NULL,      -- 'public_opinion','rumor','cyberbullying'
    platforms       JSON NOT NULL,              -- ["xhs","dy","bili","wb","ks","tieba","zhihu"]
    status          VARCHAR(20) DEFAULT 'pending', -- pending/running/paused/completed/failed
    progress        INT DEFAULT 0,
    keywords        JSON,                       -- 实际使用的搜索关键词
    config          JSON,                       -- 爬取参数
    error_message   TEXT,
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
    started_at      DATETIME,
    completed_at    DATETIME,
    INDEX idx_status (status),
    INDEX idx_agent_type (agent_type),
    INDEX idx_created (created_at)
);

-- 平台子任务（每个平台一个）
CREATE TABLE crawl_subtasks (
    id               BIGINT AUTO_INCREMENT PRIMARY KEY,
    task_id          VARCHAR(64) NOT NULL,
    platform         VARCHAR(20) NOT NULL,
    status           VARCHAR(20) DEFAULT 'pending', -- pending/login_wait/running/completed/failed
    progress         INT DEFAULT 0,
    items_crawled    INT DEFAULT 0,
    comments_crawled INT DEFAULT 0,
    error_message    TEXT,
    started_at       DATETIME,
    completed_at     DATETIME,
    UNIQUE KEY uk_task_platform (task_id, platform),
    INDEX idx_status (status)
);
```

### 4.2 登录态管理

```sql
-- 平台 Cookie 持久化
CREATE TABLE platform_sessions (
    id              BIGINT AUTO_INCREMENT PRIMARY KEY,
    platform        VARCHAR(20) NOT NULL UNIQUE,
    cookies         JSON NOT NULL,
    login_method    VARCHAR(20) NOT NULL,       -- 'qrcode','cookie','manual'
    status          VARCHAR(20) DEFAULT 'unknown', -- active/expired/unknown
    last_verified   DATETIME,
    updated_at      DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
);
```

### 4.3 数据标注与关联

```sql
-- 内容与任务的多对多关联
CREATE TABLE content_task_relations (
    id              BIGINT AUTO_INCREMENT PRIMARY KEY,
    content_table   VARCHAR(50) NOT NULL,       -- 'bilibili_video', 'xhs_note' 等
    content_id      BIGINT NOT NULL,
    task_id         VARCHAR(64) NOT NULL,
    agent_type      VARCHAR(32) NOT NULL,       -- 'public_opinion','rumor','cyberbullying'
    tags            JSON,                       -- 情绪标签 {"sarcasm": 0.85, "opposition": 0.72}
    relevance_score FLOAT,
    added_at        DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uk_content_task (content_table, content_id, task_id),
    INDEX idx_agent (agent_type),
    INDEX idx_task (task_id)
);
```

### 4.4 原有表不变

bilibili_video, douyin_aweme, xhs_note, weibo_note, kuaishou_video, tieba_note, zhihu_content 及各自评论表、creator 表保持原样，通过 content_task_relations 间接关联。

---

## 5. 三 Agent 爬取策略

### 5.1 共享引擎 + 差异化关键词

三个 Agent 共享同一套爬取引擎，区别仅在关键词构造和结果后处理：

| 维度 | 舆情 Agent | 谣言 Agent | 网暴 Agent |
|---|---|---|---|
| agent_type | public_opinion | rumor | cyberbullying |
| 输入 | 主题词 | 主题词 | 主题词 + 被攻击者名称 |
| 关键词策略 | LLM 扩展主题词 | 主题词 + 谣言衍生词（辟谣/假的/谣言/真相） | 被攻击者 + 攻击性衍生词 |
| 结果筛选 | 全量保留 | NLP 初筛疑似谣言 | NLP 初筛攻击性内容 |
| 数据侧重 | 内容 + 评论 | 内容 + 评论 | 评论为主 |

### 5.2 智能调度器逻辑

`webapp/tasks/crawl_task.py` 执行流程：

1. **去重查询**：查 `crawl_tasks` 表，看同主题是否有已完成/进行中的任务
2. **已有数据复用**：查 `content_task_relations`，同主题已有数据直接标注引用，跳过重复爬取
3. **关键词合并**：三个 Agent 的搜索关键词去重合并，同一关键词只发一次平台请求
4. **结果分发**：爬到的内容根据匹配的关键词来源，自动标注属于哪个 Agent，写入 `content_task_relations`
5. **并行执行**：对每个平台派发独立的 Celery 子任务 `crawl_platform_subtask`
6. **NLP 后处理**：所有子任务完成后，触发 `analyze_task` 做情绪标注

### 5.3 关键词合并示例

主题："某企业食品安全事件"，同时启动舆情 + 谣言 Agent：

```
舆情 Agent 关键词: ["某企业食品安全", "某企业事件", "食品安全问题"]
谣言 Agent 关键词: ["某企业食品安全", "某企业辟谣", "某企业假的", "食品安全谣言"]

合并去重后实际搜索: ["某企业食品安全", "某企业事件", "食品安全问题",
                    "某企业辟谣", "某企业假的", "食品安全谣言"]

每条搜索结果标注:
  - "某企业食品安全" → [舆情, 谣言]  (两个 Agent 都需要)
  - "某企业辟谣"     → [谣言]         (仅谣言 Agent)
  - "某企业事件"     → [舆情]         (仅舆情 Agent)
```

---

## 6. NLP 情绪分析层

### 6.1 标签体系

```
语气/情绪标签体系 (v1)
├── 情绪类 (Emotion)
│   ├── anger          愤怒
│   ├── sadness        悲伤
│   ├── fear           恐惧
│   ├── disgust        厌恶
│   └── surprise       惊讶
├── 立场类 (Stance)
│   ├── support        支持
│   ├── opposition     反对
│   ├── neutral        中立
│   └── ambiguous      模糊
├── 修辞类 (Rhetoric)
│   ├── sarcasm        反讽
│   ├── passive_agg    阴阳怪气
│   ├── mockery        嘲讽
│   └── satire         讽刺
├── 交互类 (Interaction)
│   ├── questioning    质疑
│   ├── call_to_action 号召
│   ├── gratitude      感谢
│   └── justification  辩护
└── 信息类 (Information)
    ├── factual        陈述事实
    ├── personal       个人经历
    └── rumor_spread   传谣倾向
```

每条内容可有多个标签，每个标签带置信度 (0-1)。

### 6.2 分阶段实现路线

| 阶段 | 标签范围 | 方式 | 时机 |
|---|---|---|---|
| Phase 1 | 修辞类 4 个 + 立场类 4 个 (共 8 个) | DeepSeek/Qwen LLM few-shot | 基础设施完成后立即 |
| Phase 2 | + 情绪类 5 个 + 交互类 4 个 (共 17 个) | LLM few-shot + 积累人工校正数据 | Phase 1 稳定运行后 |
| Phase 3 | + 信息类 3 个 (共 20 个) | MacBERT/RoBERTa-wwm 微调 | 积累 500+ 校正样本后 |

### 6.3 Phase 1 LLM 标注流程

对每条爬取内容，调用 LLM API：

```
Prompt: 对以下社交媒体内容进行语气和立场标注。
从修辞类 [sarcasm, passive_agg, mockery, satire] 和立场类 [support, opposition, neutral, ambiguous] 中选择适用的标签。
每个标签给出 0-1 的置信度。只返回 JSON。

内容: "{text}"

输出格式: {"rhetoric": {"sarcasm": 0.0, ...}, "stance": {"support": 0.0, ...}}
```

结果写入 `content_task_relations.tags` JSON 字段。

---

## 7. 前端页面

### 7.1 导航结构

顶部导航栏：[概览] [创建任务] [任务监控] [数据浏览] [登录管理] [导出]

### 7.2 页面功能

**概览 Dashboard**
- 数据库概览：各平台内容总数、今日新增、最近爬取时间
- 活跃任务：正在运行的任务卡片（进度条 + 当前平台状态）
- 快捷入口

**创建任务**
- 输入主题词
- 选择 Agent 类型：舆情检测 / 谣言检测 / 网暴检测（可多选并行）
- 网暴检测额外输入被攻击者名称
- 选择平台：7 个复选框 + 全选
- 登录方式：扫码 / 已保存 Cookie / 逐平台指定
- 爬取参数：条数上限、是否爬评论、评论数上限
- 提交后跳转任务监控页

**任务监控**
- 任务卡片列表，时间倒序
- 每个任务展开可见 7 个平台子任务进度条
- SSE 实时推送进度
- 操作：暂停 / 恢复 / 取消 / 查看结果

**数据浏览**
- 左侧筛选栏：平台多选、任务/主题、情绪标签、时间范围、关键词搜索
- 右侧卡片列表：平台图标、标题、摘要、标签徽章、互动数据
- 点击展开详情：完整内容 + 评论 + 情绪标签详情

**登录管理**
- 7 个平台卡片：登录状态、上次验证时间
- 操作：扫码登录（弹二维码）、导入 Cookie、验证有效性

**数据导出**
- 导出范围：按任务 / 时间 / 筛选条件
- 格式：JSON / CSV / Excel
- 字段选择
- 下载

---

## 8. REST API

Flask 端口 8080，API 前缀 `/api/v1`。

### 任务管理

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/tasks` | 创建爬取任务 |
| GET | `/tasks` | 任务列表（分页+筛选） |
| GET | `/tasks/<task_id>` | 任务详情（含子任务） |
| POST | `/tasks/<task_id>/pause` | 暂停 |
| POST | `/tasks/<task_id>/resume` | 恢复 |
| POST | `/tasks/<task_id>/cancel` | 取消 |
| DELETE | `/tasks/<task_id>` | 删除 |
| GET | `/tasks/<task_id>/stream` | SSE 实时进度 |

### 数据查询

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/data` | 内容列表（多维筛选） |
| GET | `/data/<table>/<id>` | 内容详情（含评论） |
| GET | `/data/<table>/<id>/labels` | 情绪标签详情 |
| POST | `/data/batch-label` | 批量触发 NLP 标注 |

### 登录管理

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/auth/platforms` | 所有平台登录状态 |
| POST | `/auth/<platform>/qrcode` | 获取登录二维码 |
| POST | `/auth/<platform>/cookie` | 导入 Cookie |
| GET | `/auth/<platform>/verify` | 验证 Cookie |
| DELETE | `/auth/<platform>` | 清除登录态 |

### 数据导出

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/export` | 创建导出任务 |
| GET | `/export/<id>/status` | 导出进度 |
| GET | `/export/<id>/download` | 下载文件 |

### 系统

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/status` | 系统状态（DB/Redis/Worker） |

---

## 9. Celery 任务

### crawl_task (主任务)

1. 查 `crawl_tasks` 检查同主题已有数据
2. 调用 `keyword_builder` 按 agent 类型构造关键词
3. 合并去重关键词
4. 对每个平台派发 `crawl_platform_subtask`
5. 等待所有子任务完成
6. 触发 `analyze_task` 做 NLP 标注
7. 更新任务状态

### crawl_platform_subtask (平台子任务)

1. 检查 `platform_sessions` Cookie 状态
2. 无效 → 状态改为 `login_wait`，SSE 通知前端
3. 有效 → 调用 `crawl_engine` 执行爬取
4. 逐条入库 + 写 `content_task_relations`
5. SSE 推送进度

### analyze_task (NLP 分析)

1. 取出任务的未标注内容
2. 批量调用 LLM API (few-shot)
3. 结果写入 `content_task_relations.tags`

### export_task (导出)

1. 按筛选条件查询数据
2. 生成 JSON/CSV/Excel 文件
3. 存入 `exports/` 目录

### Celery 配置

```python
broker_url = 'redis://localhost:6379/0'
result_backend = 'redis://localhost:6379/1'
worker_concurrency = 4
task_routes = {
    'crawl_platform_subtask': {'queue': 'crawl'},
    'analyze_task': {'queue': 'analyze'},
}
```

---

## 10. 与 BettaFish 的集成

### 数据通道

- **共享数据库**：BettaFish InsightEngine 直接读取 MindSpider 写入的平台内容表，无需 API 调用
- **REST API**：BettaFish 可通过 `http://localhost:8080/api/v1/` 查询数据、触发爬取任务

### BettaFish 调用 MindSpider 的场景

1. 用户在 BettaFish 搜索时，InsightEngine 发现数据库相关数据不足
2. BettaFish 调用 MindSpider API `POST /api/v1/tasks` 触发定向爬取
3. 爬取完成后 InsightEngine 重新查询数据库

---

## 11. 实现优先级

### Phase 0: 基础设施 (本次)

1. 搭建 Flask + Celery + Redis 后端骨架
2. 搭建 Vue 3 + Vite 前端骨架
3. 数据库 Schema 创建 (crawl_tasks, crawl_subtasks, platform_sessions, content_task_relations)
4. 登录管理 (Cookie 持久化 + 二维码登录)
5. 舆情 Agent 全流程 (创建任务 → 爬取 → 存储 → 浏览)
6. 数据浏览与搜索页面
7. 数据导出 (JSON + CSV/Excel)

### Phase 1: NLP 分析

8. 修辞类 + 立场类标签的 LLM few-shot 标注
9. 前端标签筛选 UI

### Phase 2: 谣言 + 网暴 Agent

10. 谣言 Agent (关键词策略 + 筛选)
11. 网暴 Agent (关键词策略 + 筛选)
12. 智能调度器 (跨 Agent 去重 + 数据复用)

### Phase 3: NLP 扩展

13. 情绪类 + 交互类标签
14. 积累训练数据
15. MacBERT 微调模型替换 LLM API
