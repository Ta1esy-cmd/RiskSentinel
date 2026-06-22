# BettaFish 集成前端系统 — 数据获取 & 舆情分析模块详细结构说明

> 设计风格：深色科技风（Dark Tech）— 以深蓝/暗灰为主色调，搭配青色(#00E5FF)和电光紫(#B388FF)作为强调色，使用等宽字体和网格线营造数据监控氛围

---

## 一、模块总览与数据流

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         BettaFish 集成前端系统                               │
│                                                                             │
│  ┌──────────────┐     ┌──────────────┐     ┌──────────────────────────┐   │
│  │  数据获取     │────▶│  舆情分析     │────▶│  内容检测 (谣言/妄议/网暴) │   │
│  │  MindSpider  │     │  BettaFish   │     │                          │   │
│  └──────────────┘     └──────────────┘     └──────────────────────────┘   │
│         │                    │                      │                      │
│         ▼                    ▼                      ▼                      │
│  ┌──────────────┐     ┌──────────────┐     ┌──────────────────────────┐   │
│  │  数据浏览     │     │  分析报告     │     │  策略生成                 │   │
│  │  DataBrowser │     │  ReportView  │     │  StrategyGen             │   │
│  └──────────────┘     └──────────────┘     └──────────────────────────┘   │
│                                                                             │
│  ┌──────────────┐     ┌──────────────┐     ┌──────────────────────────┐   │
│  │  未来预测     │◀───│  效果评估     │◀───│  策略迭代反馈             │   │
│  │  Prediction  │     │  Evaluation  │     │                          │   │
│  └──────────────┘     └──────────────┘     └──────────────────────────┘   │
│                                                                             │
│  ┌──────────────────────────────────────────────────────────────────────┐  │
│  │                        大屏展示 Dashboard                            │  │
│  └──────────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────────┘
```

### 数据流转核心接口

```
MindSpider 爬取数据 ──▶ PostgreSQL (平台内容表)
                              │
                   ┌──────────┼──────────┐
                   ▼          ▼          ▼
            舆情分析引擎  内容标注引擎  数据浏览API
            (InsightEngine) (ContentLabeler)
                   │          │
                   ▼          ▼
            分析报告     标注结果(content_labels)
                   │          │
                   └─────┬────┘
                         ▼
                   策略生成模块
```

---

## 二、模块一：数据获取（MindSpider）

### 2.1 页面路由结构

| 路由路径 | 页面组件 | 功能 |
|----------|---------|------|
| `/dashboard` | `Dashboard.vue` | 系统总览仪表盘 |
| `/crawl/login` | `LoginManager.vue` | 平台登录管理 |
| `/crawl/create` | `TaskCreate.vue` | 创建爬取任务 |
| `/crawl/monitor` | `TaskMonitor.vue` | 任务监控与进度 |
| `/crawl/data` | `DataBrowser.vue` | 数据浏览与检索 |
| `/crawl/export` | `ExportView.vue` | 数据导出 |

### 2.2 后端接口详细字段

#### 2.2.1 任务管理接口

**POST `/api/v1/tasks`** — 创建任务

请求字段：
```jsonc
{
  "topic": "华为享界S9舆论",          // string, 必填, 200字上限
  "agent_type": "public_opinion",    // enum: "default"|"public_opinion"|"rumor"|"cyberbullying"
  "platforms": ["douyin","bilibili","weibo","zhihu"],  // string[], 支持的7个平台
  "config": {                        // object, 可选
    "max_notes": 50                  // 每平台最大爬取数, 默认50
  }
}
```

响应字段：
```jsonc
{
  "success": true,
  "task_id": "8e4b29423bde4afc"     // 16位hex ID
}
```

**GET `/api/v1/tasks`** — 任务列表

查询参数：
| 参数 | 类型 | 默认 | 说明 |
|------|------|------|------|
| `page` | int | 1 | 页码 |
| `page_size` | int | 20 | 每页条数 |
| `status` | string | - | 过滤: pending/analyzing/awaiting_keywords/running/completed/failed |

响应字段：
```jsonc
{
  "success": true,
  "total": 42,
  "page": 1,
  "page_size": 20,
  "tasks": [
    {
      "task_id": "8e4b29423bde4afc",
      "topic": "华为享界S9舆论",
      "agent_type": "public_opinion",
      "platforms": ["douyin", "bilibili"],
      "status": "awaiting_keywords",   // 状态机见下文
      "progress": 0,                    // 0-100
      "keywords": ["华为享界S9", "享界S9续航", ...],  // string[] | null
      "analysis": {                     // Phase 1 Recon 输出 | null
        "analysis": {
          "event_summary": "事件概述...",
          "key_entities": ["华为", "享界", "余承东"],
          "key_topics": ["产品质量", "舆论反应"],
          "intent": "了解华为享界S9上市后的舆论反应",
          "initial_keywords": ["华为享界S9", "享界S9评价"]
        },
        "samples": [
          {"platform": "douyin", "notes_count": 5, "comments_count": 120}
        ],
        "sampled_content_count": 15,
        "synthesis": {
          "discovered_entities": [...],
          "angles": ["产品质量", "价格争议", "品牌竞争"],
          "keywords": ["华为享界S9", "享界S9续航", ...],
          "reasoning": "..."
        }
      },
      "error_message": null,
      "created_at": "2026-04-24T21:00:00",
      "started_at": "2026-04-24T21:00:01",
      "completed_at": null,
      "subtasks": [
        {
          "platform": "douyin",
          "status": "completed",
          "progress": 100,
          "items_crawled": 45,
          "comments_crawled": 1200,
          "error_message": null,
          "started_at": "2026-04-24T21:05:00",
          "completed_at": "2026-04-24T21:15:00",
          "label_summary": {        // 仅完成状态有
            "total": 45,
            "rumor_high": 2,
            "bullying": 1,
            "sarcastic": 3
          }
        }
      ]
    }
  ]
}
```

任务状态机：
```
pending → analyzing → awaiting_keywords → confirmed_keywords → running → completed
  │          │                                   │                  │
  └──────────┴──────────► failed ◄───────────────┴──────────────────┘
```

**POST `/api/v1/tasks/<task_id>/confirm-keywords`** — 确认关键词

请求字段：
```jsonc
{
  "keywords": ["华为享界S9", "享界S9续航", ...]  // string[], 可选(null则保持原样)
}
```

**GET `/api/v1/tasks/<task_id>/stream`** — SSE 实时推送

SSE 事件格式：
```
data: {"task": {...}, "subtasks": [...]}
```
每2秒轮询DB，状态为 completed/failed/cancelled/awaiting_keywords 时终止。

#### 2.2.2 数据查询接口

**GET `/api/v1/data`** — 跨平台内容查询

查询参数：
| 参数 | 类型 | 默认 | 说明 |
|------|------|------|------|
| `platform` | string | "all" | 逗号分隔: "douyin,bilibili" 或 "all" |
| `keyword` | string | - | 标题/内容/source_keyword 的 LIKE 搜索 |
| `task_id` | string | - | 按任务关键词过滤 source_keyword |
| `page` | int | 1 | |
| `page_size` | int | 20 | |

响应字段：
```jsonc
{
  "success": true,
  "total": 150,
  "page": 1,
  "page_size": 20,
  "data": [
    {
      "id": 42,                        // 数据库自增ID
      "title": "华为享界S9深度评测",
      "content": "这是视频描述/文章内容...",
      "source_keyword": "华为享界S9",   // 爬取时用的关键词
      "add_ts": "1745500800",           // 入库时间戳(秒)
      "publish_ts": "1745497200",       // 发布时间戳(秒)
      "liked_count": 10000,
      "comments_count": 500,
      "share_count": 200,
      "nickname": "科技博主小明",
      "platform": "douyin",             // 平台标识
      "content_table": "douyin_aweme"   // 来源表名
    }
  ]
}
```

**GET `/api/v1/data/<content_table>/<content_id>`** — 内容详情 + 评论

响应字段：
```jsonc
{
  "success": true,
  "content": {
    "id": 42,
    "aweme_id": "7123456789",          // 平台内容ID (字段名因平台而异)
    "title": "...",
    "desc": "...",                      // 内容描述
    "create_time": "1745497200",
    "liked_count": 10000,
    "comment_count": 500,
    "share_count": 200,
    "collected_count": 1000,
    "user_info": "{\"nickname\":\"...\",\"uid\":\"...\"}",  // JSON字符串
    "video_tag": "[{\"name\":\"华为\"}]",                   // JSON字符串
    "source_keyword": "华为享界S9",
    "platform": "douyin"
  },
  "comments": [
    {
      "id": 1,
      "comment_id": "cm_123",
      "content": "这车真不错",
      "create_time": "1745498000",
      "create_date": "2025-04-25T10:00:00",
      "digg_count": 50,
      "user_info": "{\"nickname\":\"用户A\"}",
      "sub_comment_count": 3
    }
  ]
}
```

**GET `/api/v1/data/wordcloud`** — 词云图

查询参数：
| 参数 | 类型 | 默认 | 说明 |
|------|------|------|------|
| `scope` | string | "all" | "all"|"comments"|"content" |
| `content_table` | string | - | scope=comments 时必填 |
| `content_id` | int | - | scope=comments 时必填 |
| `platform` | string | - | 逗号分隔过滤 |
| `keyword` | string | - | LIKE 过滤 |
| `top_n` | int | 300 | 最大词数 |

响应字段：
```jsonc
{
  "success": true,
  "image": "data:image/png;base64,iVBOR...",  // base64编码PNG
  "total_texts": 500                             // 参与分析的文本数
}
```

#### 2.2.3 平台登录接口

**GET `/api/v1/auth/platforms`** — 平台登录状态列表

响应字段：
```jsonc
{
  "success": true,
  "platforms": [
    {
      "platform": "douyin",          // bilibili|douyin|kuaishou|xiaohongshu|weibo|tieba|zhihu
      "status": "active",            // active|expired|not_logged_in|unknown
      "login_method": "qrcode",      // qrcode|sms|manual|cookie
      "last_verified_at": "2026-04-24T20:00:00"
    }
  ]
}
```

**POST `/api/v1/auth/<platform>/cookie`** — 导入Cookie

请求字段：
```jsonc
{
  "cookies": {                        // object, 必填
    "sessionid": "xxx",
    "uid_tt": "xxx"
  },
  "login_method": "cookie"            // 可选, 默认"manual"
}
```

**POST `/api/v1/auth/<platform>/start-login`** — 启动登录

请求字段：
```jsonc
{ "method": "qrcode" }               // "qrcode"|"sms"
```

响应字段：
```jsonc
{
  "success": true,
  "login_id": "douyin_1713285600",
  "status": "launching"               // launching|qr_ready|sms_form_ready|logged_in|failed
}
```

**GET `/api/v1/auth/<platform>/login-status`** — 轮询登录状态

响应字段：
```jsonc
{
  "success": true,
  "status": "qr_ready",              // launching|qr_ready|sms_form_ready|sms_sent|logged_in|failed
  "qr_code": "data:image/png;base64,...",  // QR码图片, 仅qr_ready时有
  "error": null                       // 失败原因
}
```

#### 2.2.4 数据导出接口

**POST `/api/v1/export`** — 创建导出任务

请求字段：
```jsonc
{
  "format": "csv",                   // "json"|"csv"|"excel"
  "filters": {                       // 可选
    "platform": "douyin",
    "keyword": "华为",
    "task_id": "8e4b29423bde4afc"
  },
  "fields": ["title", "desc", "liked_count", "source_keyword"]
}
```

**GET `/api/v1/export/<export_id>/download`** — 下载文件

返回文件流，Content-Type 根据格式设置。

### 2.3 前端组件详细设计

#### 2.3.1 系统总览仪表盘 (`Dashboard.vue`)

**布局**：顶部统计卡片区 + 中部活跃任务表 + 底部数据概览图表

统计卡片（4个，横向排列）：
| 卡片 | 数据来源 | 字段 |
|------|---------|------|
| 总任务数 | `GET /tasks?status=` (total) | 数字 + 趋势箭头 |
| 活跃任务 | `GET /tasks?status=running,analyzing` | 数字 + 脉冲动画 |
| 已完成 | `GET /tasks?status=completed` | 数字 + 完成率 |
| 数据总量 | 聚合查询 | 总内容数 + 总评论数 |

活跃任务表：实时 SSE 推送，显示 topic、platforms、progress、status。

**科技风视觉要素**：
- 卡片背景：深灰(#0D1B2A) + 半透明玻璃拟态
- 数字字体：`JetBrains Mono` 等宽
- 强调色：状态用青色(#00E5FF)、完成用绿色(#00E676)、错误用红色(#FF5252)
- 背景网格线：CSS repeating-linear-gradient 模拟扫描线效果

#### 2.3.2 任务创建页 (`TaskCreate.vue`)

**布局**：左侧配置面板 + 右侧实时预览

表单字段：
| 字段 | 组件 | 验证 |
|------|------|------|
| 主题 | Input | 必填, ≤200字 |
| 分析类型 | RadioGroup | default/public_opinion/rumor/cyberbullying |
| 平台选择 | CheckboxGroup | 7个平台, 至少选1个 |
| 最大爬取数 | Slider | 10-200, 默认50 |
| 平台登录状态指示 | StatusDot | 从 `/auth/platforms` 获取 |

提交后流程：
1. 调用 `POST /tasks` → 获取 task_id
2. 跳转到关键词确认弹窗
3. 轮询 `GET /tasks/<id>` 直到 status="awaiting_keywords"
4. 展示 LLM 生成的关键词列表（可编辑、增删）
5. 调用 `POST /confirm-keywords` 确认
6. 自动跳转到任务监控页

#### 2.3.3 任务监控页 (`TaskMonitor.vue`)

**布局**：顶部筛选栏 + 任务卡片列表 + SSE实时更新

每个任务卡片展示：
- 主题、分析类型标签、创建时间
- 状态进度条（带动画）
- 子任务表格（每平台一行：平台图标 + 状态 + 爬取数/评论数）
- 操作按钮：查看数据、确认关键词、取消、删除

SSE 连接：对当前可见的任务建立 EventSource，实时更新 progress 和 status。

#### 2.3.4 数据浏览页 (`DataBrowser.vue`)

**布局**：左侧筛选面板 + 右侧内容卡片网格

筛选面板字段：
| 筛选项 | 组件 | 数据源 |
|--------|------|--------|
| 平台 | CheckboxGroup | 固定7个 |
| 关键词搜索 | Input | 自由输入 |
| 关联任务 | Select | `GET /data/task-options` |
| 时间范围 | DatePicker | 日期区间 |

内容卡片展示：
- 平台图标 + 颜色标识
- 标题、内容摘要（截断100字）
- 互动数据：点赞、评论、分享
- 发布时间、爬取关键词
- 点击展开详情弹窗（完整内容 + 评论列表 + 词云）

#### 2.3.5 登录管理页 (`LoginManager.vue`)

**布局**：7个平台卡片网格，每个卡片包含：
- 平台Logo + 名称
- 登录状态指示灯（绿/灰/红）
- 最后验证时间
- 操作按钮：扫码登录 / 导入Cookie / 验证 / 清除

扫码登录流程：
1. 点击扫码 → `POST /start-login {method:"qrcode"}`
2. 轮询 `GET /login-status` → 获取 QR 码 base64 图片
3. 前端展示 QR 码 → 用户手机扫码
4. 状态变为 `logged_in` → 更新UI

---

## 三、模块二：舆情分析（BettaFish）

### 3.1 核心引擎说明

BettaFish 舆情分析由以下引擎协作完成：

| 引擎 | 文件位置 | 功能 |
|------|---------|------|
| InsightEngine | `InsightEngine/agent.py` | 深度搜索分析（搜索→总结→反思循环） |
| MediaEngine | `MediaEngine/` | 多媒体内容分析 |
| QueryEngine | `QueryEngine/` | 精准信息查询 |
| ForumEngine | `ForumEngine/` | 多智能体辩论（主持+3个引擎） |
| ReportEngine | `ReportEngine/` | 报告组装（模板→章节→渲染） |
| SentimentAnalyzer | `InsightEngine/tools/sentiment_analyzer.py` | 5级情感分类 |
| ContentLabeler | `MindSpider/webapp/services/content_labeler.py` | 谣言/欺凌/反讽标注 |

### 3.2 现有数据流（已实现）

```
MindSpider爬取 → PostgreSQL内容表
                    │
    ┌───────────────┼────────────────┐
    ▼               ▼                ▼
ContentLabeler   SentimentAnalyzer  InsightEngine
(谣言/欺凌/反讽)   (5级情感分类)      (深度搜索+报告)
    │               │                │
    ▼               ▼                ▼
content_labels   sentiment字段      Markdown报告
(标注结果表)     (分析结果中)        (文件系统)
```

### 3.3 需要新建的接口（舆情分析模块专属）

#### 3.3.1 舆情分析任务接口

**POST `/api/v1/analysis`** — 创建分析任务

请求字段：
```jsonc
{
  "task_id": "8e4b29423bde4afc",     // 关联的爬取任务ID
  "analysis_type": "comprehensive",   // "comprehensive"|"sentiment"|"rumor"|"trend"
  "platforms": ["douyin", "bilibili"], // 可选, 默认全部
  "config": {
    "enable_sentiment": true,          // 启用情感分析
    "enable_labeling": true,           // 启用内容标注
    "enable_deep_search": true,        // 启用InsightEngine深度搜索
    "enable_report": true,             // 生成报告
    "report_format": "html"            // "markdown"|"html"|"pdf"
  }
}
```

响应字段：
```jsonc
{
  "success": true,
  "analysis_id": "analysis_a1b2c3d4",
  "status": "pending"
}
```

**GET `/api/v1/analysis/<analysis_id>`** — 获取分析结果

响应字段：
```jsonc
{
  "success": true,
  "analysis_id": "analysis_a1b2c3d4",
  "task_id": "8e4b29423bde4afc",
  "status": "completed",              // pending|running|completed|failed
  "progress": 100,
  "created_at": "2026-04-24T21:30:00",
  "completed_at": "2026-04-24T21:45:00",

  // 情感分析汇总
  "sentiment_summary": {
    "total_analyzed": 6900,            // 分析的总条数
    "distribution": {
      "very_positive": 1200,
      "positive": 2100,
      "neutral": 1800,
      "negative": 1200,
      "very_negative": 600
    },
    "average_confidence": 0.85,
    "by_platform": {
      "douyin": {"positive": 1800, "neutral": 1200, "negative": 800},
      "bilibili": {"positive": 1500, "neutral": 600, "negative": 1000}
    },
    "trend": [                         // 按时间段的情感变化
      {"period": "2026-04-20", "positive_ratio": 0.45, "negative_ratio": 0.18},
      {"period": "2026-04-21", "positive_ratio": 0.42, "negative_ratio": 0.22}
    ]
  },

  // 内容标注汇总
  "label_summary": {
    "total_labeled": 190,
    "rumor": {
      "high": 5,          // rumor_score >= 60
      "medium": 15,       // 30-59
      "low": 170          // 0-29
    },
    "bullying": {
      "high": 2,
      "medium": 8,
      "low": 20,
      "none": 160
    },
    "sarcasm": {
      "detected": 25,     // is_sarcastic = 1
      "clean": 165        // is_sarcastic = 0
    },
    "avg_sarcasm_confidence": 0.72
  },

  // 关键实体和话题
  "key_findings": {
    "entities": [
      {"name": "华为", "type": "组织", "frequency": 5200, "sentiment": "positive"},
      {"name": "享界S9", "type": "产品", "frequency": 4800, "sentiment": "neutral"},
      {"name": "余承东", "type": "人物", "frequency": 1200, "sentiment": "mixed"}
    ],
    "hot_topics": [
      {"topic": "续航能力", "count": 1500, "sentiment_trend": "positive"},
      {"topic": "价格争议", "count": 1200, "sentiment_trend": "negative"},
      {"topic": "品牌竞争", "count": 800, "sentiment_trend": "neutral"}
    ],
    "risk_indicators": [
      {"type": "rumor", "severity": "high", "description": "关于电池安全隐患的不实传言"},
      {"type": "bullying", "severity": "medium", "description": "针对车主的嘲讽评论"}
    ]
  },

  // 报告
  "report": {
    "report_id": "rpt_20260424_213000",
    "format": "html",
    "url": "/api/v1/analysis/analysis_a1b2c3d4/report",
    "generated_at": "2026-04-24T21:45:00"
  }
}
```

#### 3.3.2 情感趋势接口

**GET `/api/v1/analysis/<analysis_id>/sentiment-trend`**

查询参数：
| 参数 | 类型 | 说明 |
|------|------|------|
| `granularity` | string | "hour"|"day"|"week" |
| `platform` | string | 可选, 单平台过滤 |

响应字段：
```jsonc
{
  "success": true,
  "data": [
    {
      "period": "2026-04-20",
      "total": 500,
      "very_positive": 80,
      "positive": 160,
      "neutral": 140,
      "negative": 80,
      "very_negative": 40,
      "avg_confidence": 0.82,
      "top_keywords": ["续航", "安全", "价格"]
    }
  ]
}
```

#### 3.3.3 标注结果接口

**GET `/api/v1/analysis/<analysis_id>/labels`**

查询参数：
| 参数 | 类型 | 说明 |
|------|------|------|
| `platform` | string | 可选 |
| `rumor_min` | int | 谣言分数下限 |
| `bullying_level` | string | "none"|"low"|"medium"|"high" |
| `page` | int | |
| `page_size` | int | |

响应字段：
```jsonc
{
  "success": true,
  "total": 190,
  "page": 1,
  "page_size": 20,
  "labels": [
    {
      "id": 1,
      "content_table": "douyin_aweme",
      "content_id": "7123456789",
      "task_id": "8e4b29423bde4afc",
      "rumor_score": 85,
      "bullying_level": "none",
      "is_sarcastic": true,
      "sarcasm_confidence": 0.91,
      "sentiment": "negative",
      "label_details": {
        "reason": "该内容包含未经证实的安全隐患传言，建议进一步核实",
        "sarcasm_analysis": "表面正向措辞但实际在讽刺产品质量"
      },
      "labeled_at": "2026-04-24T21:40:00",
      // 关联的原始内容
      "content": {
        "title": "享界S9电池真相...",
        "platform": "douyin",
        "liked_count": 5000
      }
    }
  ]
}
```

#### 3.3.4 分析报告接口

**GET `/api/v1/analysis/<analysis_id>/report`** — 获取报告内容

响应：根据报告格式返回不同 Content-Type
- HTML: `text/html`
- Markdown: `text/markdown`
- PDF: `application/pdf`

**GET `/api/v1/analysis/<analysis_id>/report/structure`** — 报告结构

响应字段：
```jsonc
{
  "success": true,
  "structure": {
    "title": "华为享界S9舆情分析报告",
    "generated_at": "2026-04-24T21:45:00",
    "chapters": [
      {
        "title": "事件概述",
        "summary": "...",
        "word_count": 500
      },
      {
        "title": "舆论态势分析",
        "summary": "...",
        "word_count": 1200
      },
      {
        "title": "情感趋势",
        "summary": "...",
        "word_count": 800
      },
      {
        "title": "风险预警",
        "summary": "...",
        "word_count": 600
      },
      {
        "title": "结论与建议",
        "summary": "...",
        "word_count": 400
      }
    ],
    "total_word_count": 3500
  }
}
```

#### 3.3.5 平台对比接口

**GET `/api/v1/analysis/<analysis_id>/platform-comparison`**

响应字段：
```jsonc
{
  "success": true,
  "comparison": [
    {
      "platform": "douyin",
      "total_content": 190,
      "total_comments": 6917,
      "sentiment": {
        "positive_ratio": 0.48,
        "negative_ratio": 0.18,
        "neutral_ratio": 0.34
      },
      "top_topics": ["续航", "外观", "价格"],
      "engagement_rate": 0.065,        // 互动率
      "rumor_count": 5,
      "bullying_count": 2
    },
    {
      "platform": "bilibili",
      "total_content": 150,
      "total_comments": 3200,
      "sentiment": { ... },
      "top_topics": ["技术分析", "对比测评", "品牌"],
      "engagement_rate": 0.045,
      "rumor_count": 2,
      "bullying_count": 1
    }
  ]
}
```

### 3.4 前端组件详细设计

#### 3.4.1 舆情分析总览页 (`AnalysisOverview.vue`)

路由：`/analysis`

**布局**：顶部任务选择器 + 分析触发区 + 下方结果展示区

核心功能：
1. 选择已完成的爬取任务 → 触发分析
2. 展示分析进度（复用SSE模式）
3. 分析完成后展示总览卡片：
   - 情感分布饼图（5级）
   - 谣言/网暴/反讽统计
   - 平台对比柱状图
   - 关键实体词云

#### 3.4.2 情感分析页 (`SentimentView.vue`)

路由：`/analysis/sentiment`

**布局**：情感趋势折线图 + 平台对比 + 热词分析

核心展示：
- 情感趋势折线图（按天/小时粒度，5条线对应5级情感）
- 平台情感对比雷达图
- 热词TOP50气泡图（词频=大小，情感=颜色）
- 情感突变点标注（某时间段负面情感突增）

#### 3.4.3 内容标注页 (`LabelView.vue`)

路由：`/analysis/labels`

**布局**：顶部统计卡 + 筛选面板 + 标注列表

统计卡片（4个）：
| 卡片 | 数据 |
|------|------|
| 谣言高危 | rumor_score ≥ 60 的条数 |
| 网暴检测 | bullying_level in (medium, high) |
| 反讽检测 | is_sarcastic = 1 |
| 总标注数 | 全部标注条数 |

标注列表：每行展示原始内容 + 标注结果（颜色编码严重程度）

#### 3.4.4 分析报告页 (`ReportView.vue`)

路由：`/analysis/report`

**布局**：左侧报告章节目录 + 右侧报告内容渲染

核心功能：
- 报告大纲导航（点击跳转对应章节）
- HTML/Markdown 报告内容渲染
- 导出按钮（PDF/打印）
- 历史报告列表与对比

---

## 四、跨模块数据流接口汇总

### 4.1 数据获取 → 舆情分析

| 触发方式 | 接口 | 传递数据 |
|----------|------|---------|
| 自动触发 | 爬取任务完成后自动创建分析任务 | `task_id`, `platforms` |
| 手动触发 | `POST /api/v1/analysis` | `task_id`, `analysis_type`, `config` |

传递的核心数据：
```
crawl_tasks.task_id ──▶ analysis.task_id (关联)
crawl_tasks.platforms ──▶ 决定分析哪些平台数据
crawl_tasks.keywords ──▶ 分析范围界定
douyin_aweme/bilibili_video/... (内容表) ──▶ 分析引擎的输入数据
douyin_aweme_comment/bilibili_video_comment/... (评论表) ──▶ 情感分析的输入
content_labels (标注结果) ──▶ 舆情汇总的组成部分
```

### 4.2 舆情分析 → 后续模块（预留）

| 目标模块 | 传递数据 | 接口预留 |
|----------|---------|---------|
| 内容检测 | `analysis.label_summary` | `POST /api/v1/detection` |
| 策略生成 | `analysis.key_findings.risk_indicators` | `POST /api/v1/strategy` |
| 未来预测 | `analysis.sentiment_summary.trend` | `POST /api/v1/prediction` |
| 大屏展示 | 全部汇总数据 | WebSocket `/ws/dashboard` |

---

## 五、前端技术架构

### 5.1 技术栈

| 层级 | 技术 | 说明 |
|------|------|------|
| 框架 | Vue 3 + TypeScript | Composition API |
| 构建 | Vite | HMR, 按需加载 |
| UI库 | Element Plus + 自定义科技风组件 | 深色主题覆盖 |
| 状态管理 | Pinia | 模块化 Store |
| 路由 | Vue Router 4 | 嵌套路由, 路由守卫 |
| 图表 | ECharts 5 | 深色主题, 科技感配色 |
| HTTP | Axios | 拦截器统一处理 |
| 实时 | EventSource (SSE) | 任务进度推送 |

### 5.2 目录结构

```
src/
├── api/                    # API 请求层
│   ├── client.ts           # Axios 实例 + 拦截器
│   ├── tasks.ts            # 爬取任务接口
│   ├── data.ts             # 数据查询接口
│   ├── auth.ts             # 平台登录接口
│   ├── export.ts           # 导出接口
│   ├── analysis.ts         # 舆情分析接口 (新增)
│   ├── labels.ts           # 标注结果接口 (新增)
│   └── report.ts           # 报告接口 (新增)
├── stores/                 # Pinia 状态管理
│   ├── task.ts             # 任务状态
│   ├── filter.ts           # 筛选条件
│   ├── analysis.ts         # 分析状态 (新增)
│   └── app.ts              # 全局状态
├── views/                  # 页面组件
│   ├── Dashboard.vue       # 系统总览
│   ├── crawl/              # 数据获取模块
│   │   ├── LoginManager.vue
│   │   ├── TaskCreate.vue
│   │   ├── TaskMonitor.vue
│   │   ├── DataBrowser.vue
│   │   └── ExportView.vue
│   └── analysis/           # 舆情分析模块 (新增)
│       ├── AnalysisOverview.vue
│       ├── SentimentView.vue
│       ├── LabelView.vue
│       └── ReportView.vue
├── components/             # 通用组件
│   ├── common/
│   │   ├── TechCard.vue        # 科技风卡片
│   │   ├── GlitchText.vue      # 故障风文字
│   │   ├── PulseDot.vue        # 状态脉冲点
│   │   └── ScanLine.vue        # 扫描线背景
│   ├── charts/
│   │   ├── SentimentPie.vue    # 情感分布饼图
│   │   ├── TrendLine.vue       # 趋势折线图
│   │   ├── PlatformRadar.vue   # 平台雷达图
│   │   ├── WordCloudChart.vue  # 词云
│   │   └── HeatMap.vue         # 热力图
│   ├── PlatformIcon.vue
│   ├── StatusBadge.vue
│   └── FilterPanel.vue
├── styles/                 # 全局样式
│   ├── variables.scss       # CSS 变量 (颜色/字体/间距)
│   ├── theme.scss           # 科技风主题覆盖
│   ├── animations.scss      # 动画定义
│   └── grid.scss            # 网格布局工具类
├── router/
│   └── index.ts             # 路由定义
└── App.vue
```

### 5.3 科技风设计规范

#### CSS 变量

```scss
:root {
  // 主色调
  --bg-primary: #0A0E17;          // 深空蓝背景
  --bg-secondary: #0D1B2A;        // 次级背景
  --bg-card: rgba(13, 27, 42, 0.8); // 半透明卡片
  --bg-glass: rgba(0, 229, 255, 0.05); // 玻璃拟态

  // 强调色
  --accent-cyan: #00E5FF;          // 主强调 - 青色
  --accent-purple: #B388FF;        // 次强调 - 电光紫
  --accent-green: #00E676;         // 成功/正向
  --accent-red: #FF5252;           // 错误/负面
  --accent-orange: #FF9100;        // 警告/中性

  // 文字
  --text-primary: #E0E0E0;
  --text-secondary: #90A4AE;
  --text-muted: #546E7A;

  // 边框
  --border-main: rgba(0, 229, 255, 0.15);
  --border-active: rgba(0, 229, 255, 0.4);

  // 字体
  --font-mono: 'JetBrains Mono', 'Fira Code', monospace;
  --font-display: 'Orbitron', sans-serif;
  --font-body: 'Noto Sans SC', sans-serif;

  // 特效
  --glow-cyan: 0 0 10px rgba(0, 229, 255, 0.3);
  --glow-purple: 0 0 10px rgba(179, 136, 255, 0.3);
}
```

#### 核心动画效果

- **数据加载**: 扫描线从左到右扫过卡片（repeating-linear-gradient + animation）
- **状态变化**: 数字变化时用计数器动画（countUp.js）
- **进度条**: 青色渐变 + 流光效果（linear-gradient + translateX）
- **卡片悬浮**: 微弱上浮 + 边框青色发光
- **数据刷新**: 淡入淡出 + 微弱闪烁

---

## 六、Phase 0: 文档发现总结

### 已确认存在的后端能力

| 能力 | 文件位置 | 状态 |
|------|---------|------|
| 任务 CRUD + SSE | `webapp/api/tasks.py` | ✅ 完整 |
| 跨平台数据查询 | `webapp/api/data.py` | ✅ 完整 |
| 平台登录管理 | `webapp/api/auth.py` | ✅ 完整 |
| 数据导出 | `webapp/api/export.py` | ✅ 完整(基础) |
| 情感分析 | `InsightEngine/tools/sentiment_analyzer.py` | ✅ 可用 |
| 内容标注 | `webapp/services/content_labeler.py` | ✅ 可用 |
| 报告生成 | `ReportEngine/` | ✅ 可用 |
| 深度搜索 | `InsightEngine/agent.py` | ✅ 可用 |

### 需要新建的后端接口

| 接口 | 说明 | 优先级 |
|------|------|--------|
| `POST/GET /api/v1/analysis` | 舆情分析任务管理 | P0 |
| `GET /api/v1/analysis/<id>/sentiment-trend` | 情感趋势数据 | P0 |
| `GET /api/v1/analysis/<id>/labels` | 标注结果查询 | P0 |
| `GET /api/v1/analysis/<id>/report` | 报告内容获取 | P0 |
| `GET /api/v1/analysis/<id>/platform-comparison` | 平台对比 | P1 |

### 需要新建的前端页面

| 页面 | 路由 | 优先级 |
|------|------|--------|
| 舆情分析总览 | `/analysis` | P0 |
| 情感分析详情 | `/analysis/sentiment` | P0 |
| 内容标注列表 | `/analysis/labels` | P0 |
| 分析报告查看 | `/analysis/report` | P0 |

### 需要新建的前端组件

| 组件 | 用途 | 优先级 |
|------|------|--------|
| TechCard | 科技风卡片容器 | P0 |
| SentimentPie | 情感分布饼图 | P0 |
| TrendLine | 趋势折线图 | P0 |
| PlatformRadar | 平台对比雷达图 | P1 |
| WordCloudChart | 词云组件 | P1 |
| GlitchText | 标题装饰效果 | P2 |
| ScanLine | 扫描线背景 | P2 |

---

## 七、实施阶段划分

### Phase 1: 数据获取模块前端重构（科技风）
- 重构现有6个页面到科技风设计
- 统一 CSS 变量、组件库、动画效果
- 验证：所有现有 API 对接正常

### Phase 2: 舆情分析后端接口开发
- 新建 `/api/v1/analysis` 系列5个接口
- 串联 InsightEngine + SentimentAnalyzer + ContentLabeler
- 验证：接口返回正确数据

### Phase 3: 舆情分析前端开发
- 4个新页面 + 图表组件
- 验证：端到端数据展示正确

### Phase 4: 模块间数据流打通
- 数据获取 → 舆情分析的自动触发
- 为后续模块预留接口
- 验证：完整业务闭环
