# BettaFish 模块化解构规格文档 — 第一批：MindSpider + ReportEngine

## 文档目的

将 BettaFish 系统中的 MindSpider 爬虫引擎和 ReportEngine 报告生成引擎进行模块化解构，产出架构参考和接口文档，供其他项目参考复用。

---

## 一、MindSpider 爬虫引擎

### 1.1 概述

MindSpider 是两阶段 AI 驱动的舆情数据采集系统：
- 阶段1（BroadTopicExtraction）：从 12 个新闻聚合源采集热点新闻，使用 LLM 提取关键词和摘要
- 阶段2（DeepSentimentCrawling）：以关键词为种子，在 7 个社交媒体平台深度爬取内容和评论

### 1.2 架构

```
MindSpider (协调器, main.py)
  │
  ├── BroadTopicExtraction/          ← 阶段1：热点采集
  │     ├── main.py                  → BroadTopicExtraction 类
  │     ├── get_today_news.py        → NewsCollector 类（异步采集12源）
  │     ├── topic_extractor.py       → TopicExtractor 类（LLM关键词提取）
  │     └── database_manager.py      → DatabaseManager 类（SQL CRUD）
  │
  ├── DeepSentimentCrawling/         ← 阶段2：深度爬取
  │     ├── main.py                  → DeepSentimentCrawling 类
  │     ├── keyword_manager.py       → KeywordManager 类（关键词读取）
  │     └── MediaCrawler/            → Playwright 驱动的 7 平台爬虫
  │           ├── base/              → 通用爬虫框架
  │           ├── bilibili/          → B站爬取模块
  │           ├── douyin/            → 抖音爬取模块
  │           ├── kuaishou/          → 快手爬取模块
  │           ├── weibo/             → 微博爬取模块
  │           ├── xhs/               → 小红书爬取模块
  │           ├── tieba/             → 百度贴吧爬取模块
  │           └── zhihu/             → 知乎爬取模块
  │
  └── schema/                        ← 数据模型
        ├── init_database.py         → 建表+视图
        ├── models_sa.py             → 核心表 ORM（daily_news, daily_topics 等）
        └── models_bigdata.py        → 7平台内容/评论/创作者表 ORM
```

### 1.3 数据流

```
12个新闻API ──异步──> NewsCollector.collect_and_save_news()
                              │
                              v
                     daily_news 表 (585条)
                              │
                              v
              TopicExtractor.extract_keywords_and_summary()
                  (DeepSeek LLM, 输入: 全部新闻标题)
                              │
                              v
                     daily_topics 表 (4条, keywords JSON + summary)
                              │
                              v
              KeywordManager.get_latest_keywords()
                              │
                              v
              MediaCrawler.run_multi_platform_crawl_by_keywords()
                    │     │     │     │     │     │     │
                    v     v     v     v     v     v     v
                   B站  抖音  快手  微博 小红书 贴吧  知乎
                    │     │     │     │     │     │     │
                    v     v     v     v     v     v     v
              bilibili_* douyin_* kuaishou_* weibo_* xhs_* tieba_* zhihu_*
              (内容表 + 评论表 + 创作者表, 共21张表)
```

### 1.4 执行流程详解

#### 阶段1: BroadTopicExtraction

```
MindSpider.run_complete_workflow()
  │
  ├── _ensure_database_ready()
  │     → 检查数据库连接
  │     → 检查表是否存在，缺失则运行 schema/init_database.py
  │
  ├── run_broad_topic_extraction()
  │     │  以子进程运行 BroadTopicExtraction/main.py
  │     │
  │     ├── Step1: NewsCollector.collect_and_save_news()
  │     │     │  异步并发请求12个源:
  │     │     │  weibo, zhihu, bilibili, toutiao, douyin,
  │     │     │  github, kuan, tieba, wallstreet, pengpai, cls, xueqiu
  │     │     │  API: https://newsnow.busiyi.world/api/s?id={source}&latest
  │     │     │  解析JSON → upsert到 daily_news 表
  │     │     │  返回: {"total": int, "new": int, "updated": int, "sources": int}
  │     │     │
  │     │     v
  │     │     daily_news 表写入 (585条示例数据)
  │     │
  │     ├── Step2: TopicExtractor.extract_keywords_and_summary()
  │     │     │  输入: 全部新闻标题 + 来源平台
  │     │     │  LLM: DeepSeek (MINDSPIDER_MODEL_NAME)
  │     │     │  提示词: "你是一名专业的新闻分析师..."
  │     │     │  输出: JSON {"keywords": [...], "summary": "..."}
  │     │     │  关键词: 最多100个
  │     │     │  摘要: 150-300字
  │     │     │  回退: LLM失败时用正则表达式提取
  │     │     │
  │     │     v
  │     │     daily_topics 表写入 (keywords JSON + summary)
  │     │
  │     └── Step3: DatabaseManager.save_daily_topics()
  │           → 将关键词数组和摘要持久化到 daily_topics 表
  │
  └── run_deep_sentiment_crawling()
        │  以子进程运行 DeepSentimentCrawling/main.py
        │
        ├── Step1: KeywordManager.get_latest_keywords()
        │     │  回退链: 当日 → 过去7天 → 硬编码备用列表
        │     │  返回: ["关键词1", "关键词2", ...]
        │     │
        │     v
        │     关键词列表
        │
        └── Step2: PlatformCrawler.run_multi_platform_crawl_by_keywords()
              │  所有平台共享同一组关键词
              │  7个平台模块并行/串行爬取:
              │
              ├── bilibili/ → B站搜索+视频信息+评论
              ├── douyin/   → 抖音搜索+视频信息+评论
              ├── kuaishou/ → 快手搜索+视频信息+评论
              ├── weibo/    → 微博搜索+笔记+评论
              ├── xhs/      → 小红书搜索+笔记+评论
              ├── tieba/    → 贴吧搜索+帖子+评论
              └── zhihu/    → 知乎搜索+回答+评论
              │
              │  每个平台爬取流程:
              │  1. Playwright打开浏览器 → 加载cookie登录态
              │  2. 搜索关键词 → 提取结果列表
              │  3. 逐条获取详情（标题/内容/互动数据）
              │  4. 获取评论（评论内容/点赞数/时间）
              │  5. 写入对应平台表 (content + comment + creator)
              │
              v
              所有平台数据表写入
              (bilibili_video/comment, douyin_aweme/comment, 等)
```

### 1.5 关键接口定义

#### NewsCollector

```python
class NewsCollector:
    async def collect_and_save_news(self) -> dict:
        """从12个新闻源异步采集并写入 daily_news 表。
        返回: {"total": int, "new": int, "updated": int, "sources": int}
        """
        # 数据源: weibo, zhihu, bilibili, toutiao, douyin,
        #         github, kuan, tieba, wallstreet, pengpai,
        #         cls, xueqiu
        # API: https://newsnow.busiyi.world/api/s?id={source}&latest
```

#### TopicExtractor

```python
class TopicExtractor:
    def extract_keywords_and_summary(self, news_items: list[dict]) -> dict:
        """使用 LLM 从新闻标题提取关键词和摘要。
        输入: [{"title": str, "source_platform": str}, ...]
        输出: {"keywords": [str, ...], "summary": str}  (最多100个关键词, 摘要150-300字)
        LLM: 配置项 MINDSPIDER_MODEL_NAME (默认 deepseek-chat)
        回退: LLM失败时使用正则表达式提取关键词
        """
```

#### KeywordManager

```python
class KeywordManager:
    def get_latest_keywords(self, target_date: date = None) -> list[str]:
        """从 daily_topics 表读取最新关键词。
        回退链: 当日 → 过去7天 → 硬编码备用列表
        返回: ["关键词1", "关键词2", ...]
        """
```

#### DeepSentimentCrawling

```python
class DeepSentimentCrawling:
    def run_crawling(self, target_date: date = None, platforms: list[str] = None) -> bool:
        """执行多平台爬取。
        platforms 可选: ["bilibili", "douyin", "kuaishou", "weibo", "xhs", "tieba", "zhihu"]
        流程: 读取关键词 → 每个平台逐个搜索 → 结果写入对应平台表
        依赖: MediaCrawler (Playwright), 需要浏览器登录态
        """
```

### 1.5 数据库 Schema

#### 核心表

| 表名 | 主键 | 关键字段 | 说明 |
|------|------|---------|------|
| `daily_news` | `news_id` | `source_platform, title, url, crawl_date, rank_position` | 每日采集的新闻 |
| `daily_topics` | `topic_id` | `topic_name, keywords (JSON), topic_description, extract_date` | LLM提取的话题 |
| `topic_news_relation` | 复合 | `topic_id (FK), news_id (FK), relation_score` | 话题-新闻关联 |
| `crawling_tasks` | `task_id` | `topic_id (FK), platform, search_keywords, task_status` | 爬取任务跟踪 |

#### 平台数据表（每个平台3张）

| 平台 | 内容表 | 评论表 | 创作者表 |
|------|--------|--------|---------|
| B站 | `bilibili_video` | `bilibili_video_comment` | `bilibili_up_info` |
| 抖音 | `douyin_aweme` | `douyin_aweme_comment` | `dy_creator` |
| 快手 | `kuaishou_video` | `kuaishou_video_comment` | — |
| 微博 | `weibo_note` | `weibo_note_comment` | `weibo_creator` |
| 小红书 | `xhs_note` | `xhs_note_comment` | `xhs_creator` |
| 贴吧 | `tieba_note` | `tieba_comment` | `tieba_creator` |
| 知乎 | `zhihu_content` | `zhihu_comment` | `zhihu_creator` |

所有内容表包含外键 `topic_id → daily_topics`, `task_id → crawling_tasks`，以及 `source_keyword` 字段追踪触发关键词。

### 1.6 外部依赖

| 依赖 | 用途 | 配置项 |
|------|------|--------|
| PostgreSQL / MySQL | 数据持久化 | `DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME, DB_DIALECT` |
| DeepSeek LLM | 关键词提取 | `MINDSPIDER_API_KEY, MINDSPIDER_BASE_URL, MINDSPIDER_MODEL_NAME` |
| Playwright | 社交媒体爬取 | MediaCrawler 内部依赖，需要浏览器登录态 |
| NewsNow API | 新闻采集 | `https://newsnow.busiyi.world/api/s?id={source}&latest` |

### 1.7 可复用边界

| 组件 | 独立性 | 复用场景 |
|------|--------|---------|
| **BroadTopicExtraction** | 完全独立 | 任何需要热点新闻采集+关键词提取的项目 |
| **TopicExtractor (LLM)** | 完全独立 | 任何需要从文本批量提取关键词的场景 |
| **DeepSentimentCrawling** | 独立（需要 MediaCrawler） | 任何需要社交媒体数据采集的项目 |
| **Schema 数据模型** | 独立 | 需要舆情数据表结构的参考 |
| **DatabaseManager** | 需适配 | 通用新闻/话题 CRUD 操作参考 |

### 1.8 复用注意事项

1. **LLM 回退**：TopicExtractor 在 LLM 失败时有正则回退，可保证不中断
2. **平台登录态**：MediaCrawler 需要浏览器 cookie，复用时需处理认证问题
3. **数据库方言**：通过 `DB_DIALECT` 配置支持 PostgreSQL 和 MySQL，SQLAlchemy ORM 屏蔽差异
4. **异步架构**：NewsCollector 使用 asyncio 异步采集，复用时可替换为同步方式

---

## 二、ReportEngine 报告生成引擎

### 2.1 概述

多阶段 LLM 驱动的报告生成流水线。接收 3 个分析引擎的报告和论坛日志，经过 5 节点管道处理，产出带交互图表（Chart.js）和数学公式（MathJax）的结构化 HTML/PDF 报告。核心设计：通过 IR（中间表示）层解耦内容生成与渲染。

### 2.2 架构

```
ReportEngine/
  ├── agent.py                      → ReportAgent (主协调器)
  │     ├── generate_report()       → 全流程编排
  │     ├── resume_report()         → 断点恢复
  │     └── _generate_chapters_loop() → 章节生成循环
  │
  ├── nodes/                        ← 5节点流水线
  │     ├── base_node.py            → BaseNode + StateMutationNode 抽象基类
  │     ├── template_selection_node.py  → 模板选择
  │     ├── document_layout_node.py     → 文档布局设计
  │     ├── word_budget_node.py         → 字数预算分配
  │     └── chapter_generation_node.py  → 章节JSON IR生成（核心）
  │
  ├── ir/                           ← 中间表示层
  │     ├── schema.py               → 16种block类型 + 12种inline mark定义
  │     └── validator.py            → IRValidator 递归校验器
  │
  ├── renderers/                    ← 渲染层
  │     ├── html_renderer.py        → HTML输出 (Chart.js + MathJax)
  │     ├── pdf_renderer.py         → PDF输出 (WeasyPrint)
  │     ├── markdown_renderer.py    → Markdown输出
  │     └── pdf_layout_optimizer.py → PDF排版优化
  │
  ├── llms/
  │     └── base.py                 → LLMClient (OpenAI兼容, 流式, 重试, 内容安全降级)
  │
  ├── prompts/
  │     └── prompts.py              → 6个系统提示词 + 5个构建函数
  │
  ├── core/
  │     ├── template_parser.py      → Markdown模板解析为TemplateSection列表
  │     └── document_composer.py    → 章节排序、锚点去重、组装Document IR
  │
  ├── state/
  │     └── state.py                → ReportCheckpoint (原子写入断点)
  │
  ├── report_template/              ← 模板库 (Markdown)
  │
  └── flask_interface.py            ← 对外API (Blueprint, 18个端点)
```

### 2.3 完整生命周期

#### 初始化阶段

```
ReportAgent.__init__(config)
  │
  ├── 加载 Settings 配置
  │     REPORT_ENGINE_API_KEY/BASE_URL/MODEL_NAME
  │     FORUM_HOST_API_KEY/BASE_URL/MODEL_NAME (救援备选)
  │     INSIGHT_ENGINE_API_KEY/BASE_URL/MODEL_NAME (救援备选)
  │     MEDIA_ENGINE_API_KEY/BASE_URL/MODEL_NAME (救援备选)
  │
  ├── 初始化 LLMClient (主LLM)
  │     → OpenAI兼容接口, max_tokens=8192, timeout=1800s
  │     → 内容安全降级: 脱敏→截断→空字符串
  │
  ├── 初始化跨引擎救援LLM客户端
  │     → ForumHost LLM, InsightEngine LLM, MediaEngine LLM
  │     → 用于JSON解析失败时的跨引擎修复
  │
  ├── 初始化 IRValidator
  │     → 16种block类型 + 12种inline mark 的递归校验
  │
  ├── 初始化 ChapterStorage
  │     → raw文件管理 + 解析文件管理
  │
  └── 初始化 4 个流水线节点
        → TemplateSelectionNode, DocumentLayoutNode,
          WordBudgetNode, ChapterGenerationNode
```

#### 流水线执行 (generate_report)

```
输入: {
    query_engine: str,    ← QueryEngine 的 Markdown 报告
    media_engine: str,    ← MediaEngine 的 Markdown 报告
    insight_engine: str,  ← InsightEngine 的 Markdown 报告
    forum_log: str        ← ForumEngine 的讨论日志
}

Step1: 输入规范化
  → 3引擎报告 + 论坛日志 → 统一字符串 map

Step2: TemplateSelectionNode.run()
  → 输入: 引擎报告摘要 + 模板目录列表
  → LLM 分析后选择最佳模板
  → 输出: {template_name: str, selection_reason: str}
  → 回退: 无匹配时使用空白自由模板

Step3: 模板解析
  → parse_template_sections(template_content)
  → Markdown 切片为 List[TemplateSection]
  → 每个 section 包含: title, content_template, guidance

Step4: DocumentLayoutNode.run()
  → 输入: 模板sections + 引擎报告
  → LLM 设计全局报告结构
  → 输出: {
      title: str,
      subtitle: str,
      tagline: str,
      hero: {type, content},
      tocPlan: [{anchor, title, emphasis}],
      themeTokens: {primary, secondary, accent, bg, surface, text},
      tocTitle: str,
      layoutNotes: str
    }
  → 失败重试: 最多2次

Step5: WordBudgetNode.run()
  → 输入: 布局设计 + 模板sections
  → LLM 分配字数预算
  → 输出: {
      totalWords: int (~40000),
      globalGuidelines: str,
      chapters: [{
        chapterId: str,
        targetWords: int,
        minWords: int,
        maxWords: int,
        emphasis: [str],
        sections: [{sectionTitle, targetWords}]
      }]
    }
  → 后处理: _normalize_word_plan() 确保类型安全

Step6: ChapterGenerationNode.run() — 循环，每章一次
  对每个 section:
    → 构建 generation_context (包含前面所有步骤的输出)
    → LLM 流式输出 JSON IR
    → 流式写入 raw 文件 + SSE 推送前端
    → JSON 解析管道:
        1. 去除 ```json fence
        2. 本地语法修复 (:=→:, 控制字符, 方括号平衡, 逗号补全)
        3. json.loads()
        4. json_repair 库
        5. RobustJSONParser (多策略)
    → IRValidator 递归校验
    → 失败处理:
        - JSON解析失败 → 跨引擎LLM救援 (依次: Report→Forum→Insight→Media)
        - 内容稀疏 → 最多3次重试
        - 全部失败 → 保留评分最高的部分章节 + 警告段落
    → 成功 → 保存 chapter JSON, 更新进度, 推送SSE

Step7: DocumentComposer.build_document()
  → 排序章节 (按 order 字段)
  → 确保锚点唯一
  → 组装完整 Document IR

Step8: HTMLRenderer.render(document_ir)
  → <head>: CSS变量(主题色) + 内联Chart.js/MathJax + CDN回退
  → <body>: 页头按钮栏 + 目录 + 逐章渲染
  → _render_block() 按 block.type 分发:
      heading → <h2-h4>
      paragraph → <p> 含 inline marks
      list → <ul>/<ol>
      table → <table> 含表头高亮
      swotTable → 四象限布局
      pestTable → PEST分析表
      blockquote → 引用块
      engineQuote → 引擎来源标注
      callout → 提示/警告框
      kpiGrid → KPI 卡片网格
      widget → Chart.js 图表 (经 ChartValidator+ChartRepairer 校验修复)
      code → 代码块
      math → MathJax 公式
      figure → 图片+标题
      hr → 分隔线
      toc → 内嵌目录
  → _hydration_script(): Chart.js实例化 + 暗色模式切换 + 导出

Step9: 持久化
  → HTML 文件 → final_reports/final_report_{id}.html
  → Document IR JSON → final_reports/chapters/report-{id}/
  → ReportState → state_{id}.json
```

#### 断点恢复

```
ReportCheckpoint:
  保存内容: 模板结果, sections, 布局设计, 字数预算, 已完成章节, 剩余sections
  写入方式: tempfile + os.rename() 原子写入

resume_report(checkpoint_path):
  → 加载 checkpoint
  → 跳过 Step2-5 (使用已保存的结果)
  → 从中断的章节继续 Step6
  → 后续步骤同正常流程
```

### 2.4 IR 中间表示层

#### Block 类型（16种）

| Block 类型 | 用途 | 关键字段 |
|-----------|------|---------|
| `heading` | 标题 | `level(2-4), text, anchor` |
| `paragraph` | 段落 | `inlines: [{text, marks}]` |
| `list` | 列表 | `ordered, items: [{inlines}]` |
| `table` | 表格 | `headers, rows, caption` |
| `swotTable` | SWOT分析 | `strengths, weaknesses, opportunities, threats` |
| `pestTable` | PEST分析 | `political, economic, social, technological` |
| `blockquote` | 引用 | `inlines, source` |
| `engineQuote` | 引擎引用 | `inlines, engine(insight/media/query), source` |
| `callout` | 提示框 | `type(info/warning/danger/tip), inlines` |
| `kpiGrid` | KPI卡片 | `items: [{label, value, unit, trend}]` |
| `widget` | 图表 | `chartType, title, data, options` |
| `code` | 代码块 | `language, code` |
| `math` | 数学公式 | `latex` |
| `figure` | 图片 | `src, caption, alt` |
| `hr` | 分隔线 | (无) |
| `toc` | 内嵌目录 | `entries: [{anchor, title}]` |

#### Inline Mark 类型（12种）

`bold`, `italic`, `underline`, `strike`, `code`, `link`, `color`, `font`, `highlight`, `subscript`, `superscript`, `math`

#### 校验规则

```
IRValidator.validate_chapter(chapter_json):
  → 检查顶层结构: {chapter: {title, blocks[]}}
  → 递归遍历每个 block:
      - type 必须在 ALLOWED_BLOCK_TYPES 中
      - 按类型校验必填字段
      - inlines 中 marks 必须在 ALLOWED_INLINE_MARKS 中
      - 嵌套 blocks (如 list.items 中可含子 block)
  → 返回: {valid: bool, errors: [str]}
```

### 2.5 关键接口定义

#### ReportAgent

```python
class ReportAgent:
    def generate_report(self, inputs: dict) -> str:
        """执行完整报告生成流水线。
        输入: {"query_engine": str, "media_engine": str, "insight_engine": str}
        输出: HTML 报告文件路径
        副作用: 写入 final_reports/ 目录
        线程安全: 通过 task_lock 互斥锁保证同一时间只有一个生成任务
        """

    def resume_report(self, checkpoint_path: str) -> str:
        """从断点恢复生成。
        输入: checkpoint 文件路径
        输出: HTML 报告文件路径
        """
```

#### 流水线节点

```python
class TemplateSelectionNode(BaseNode):
    def run(self, context: dict) -> dict:
        """输入: {engine_summaries, template_dir}
        输出: {template_name, template_content, selection_reason}
        """

class DocumentLayoutNode(BaseNode):
    def run(self, context: dict) -> dict:
        """输入: {template_sections, engine_reports}
        输出: {title, subtitle, hero, tocPlan, themeTokens}
        """

class WordBudgetNode(BaseNode):
    def run(self, context: dict) -> dict:
        """输入: {layout, template_sections}
        输出: {totalWords, globalGuidelines, chapters[{target, min, max}]}
        """

class ChapterGenerationNode(BaseNode):
    def run(self, context: dict) -> dict:
        """输入: {section, generation_context, word_budget}
        输出: 验证后的 chapter JSON dict
        内含: 流式输出 → JSON解析管道 → IR校验 → 失败重试/救援
        """
```

#### 渲染器

```python
class HTMLRenderer:
    def render(self, document_ir: dict) -> str:
        """输入: Document IR dict
        输出: 完整 HTML 字符串 (自包含, 无外部CSS/JS依赖)
        特性: Chart.js图表, MathJax公式, 暗色模式, 打印/PDF导出
        """

class PDFRenderer:
    def render(self, document_ir: dict) -> bytes:
        """输入: Document IR dict
        输出: PDF 字节流
        依赖: WeasyPrint
        """

class MarkdownRenderer:
    def render(self, document_ir: dict) -> str:
        """输入: Document IR dict
        输出: Markdown 字符串 (图表降级为数据表格)
        """
```

#### Flask Interface (18个端点)

| 方法 | 端点 | 用途 |
|------|------|------|
| GET | `/status` | 引擎就绪状态、输入文件状态、当前任务 |
| POST | `/generate` | 启动报告生成（后台线程），返回 task_id |
| GET | `/progress/<task_id>` | 轮询任务进度 |
| GET | `/stream/<task_id>` | SSE 实时事件流（章节块、日志、阶段转换） |
| GET | `/result/<task_id>` | 获取完成的报告 HTML |
| GET | `/result/<task_id>/json` | 获取结果 JSON |
| GET | `/download/<task_id>` | 下载 HTML 报告 |
| POST | `/cancel/<task_id>` | 取消运行中的任务 |
| POST | `/pause/<task_id>` | 暂停（当前章节完成后） |
| POST | `/resume/<task_id>` | 从断点恢复 |
| GET | `/checkpoints` | 列出可用断点 |
| DELETE | `/checkpoints/<task_id>` | 删除断点 |
| GET | `/templates` | 列出可用模板 |
| GET | `/log` | 读取日志 |
| POST | `/log/clear` | 清空日志 |
| GET | `/export/md/<task_id>` | 导出 Markdown |
| GET | `/export/pdf/<task_id>` | 导出 PDF |
| POST | `/export/pdf-from-ir` | 从 IR JSON 导出 PDF |

### 2.6 LLM 调用策略

#### 提示词体系

| 提示词 | 目标节点 | 输出格式 | 核心指令 |
|--------|---------|---------|---------|
| `SYSTEM_PROMPT_TEMPLATE_SELECTION` | TemplateSelectionNode | JSON `{template_name, reason}` | 从模板目录选择最佳模板，分析查询主题与模板的匹配度 |
| `SYSTEM_PROMPT_DOCUMENT_LAYOUT` | DocumentLayoutNode | JSON `{title, hero, tocPlan, themeTokens}` | 设计报告全局结构：标题、hero区、目录规划、配色方案 |
| `SYSTEM_PROMPT_WORD_BUDGET` | WordBudgetNode | JSON `{totalWords, chapters[{...}]}` | 分配每章字数预算，含emphasis列表和子章节预算，总目标~40000字 |
| `SYSTEM_PROMPT_CHAPTER_JSON` | ChapterGenerationNode | JSON `{"chapter": {blocks tree}}` | 按IR Schema生成章节JSON，严格遵循block类型和inline mark定义 |
| `SYSTEM_PROMPT_CHAPTER_JSON_REPAIR` | ChapterGenerationNode | 修复后的 JSON | 针对IR校验失败的修复尝试 |
| `SYSTEM_PROMPT_CHAPTER_JSON_RECOVERY` | 跨引擎救援 | 恢复后的 JSON | 跨引擎LLM修复，temperature=0.0确保确定性 |

所有提示词特点：
- 强制 JSON-only 输出（无 Markdown 包裹）
- 内嵌完整 IR JSON Schema 定义
- 明确列出允许的 16 种 block 类型和 12 种 inline mark
- 要求中文输出

#### 容错链

```
LLM 调用层:
  invoke() 失败
    → 内容安全降级: 脱敏重试 → 截断重试 → 返回空
    → @with_retry 装饰器自动重试

JSON 解析层 (ChapterGenerationNode):
  LLM 原始输出
    │
    ├── Step1: 去除 ```json / ``` fence
    │
    ├── Step2: 本地语法修复
    │     → := 替换为 :
    │     → 转义控制字符
    │     → 方括号/花括号平衡
    │     → 缺失逗号补全
    │
    ├── Step3: json.loads() 尝试
    │     → 先尝试原始文本
    │     → 再尝试修复后的文本
    │
    ├── Step4: json_repair 库 (可选依赖)
    │     → 第三方JSON修复库
    │
    ├── Step5: RobustJSONParser (多策略)
    │     → 清理Markdown标记
    │     → 本地修复
    │     → json_repair
    │     → 可选LLM修复
    │
    ├── Step6: 跨引擎LLM救援 (全部解析失败时)
    │     → 依次尝试 4 个LLM客户端:
    │         Report LLM → Forum LLM → Insight LLM → Media LLM
    │     → 使用 SYSTEM_PROMPT_CHAPTER_JSON_RECOVERY
    │     → temperature=0.0 确保确定性输出
    │
    └── 最终回退: 保留评分最高的部分章节 + 追加警告段落

内容质量层:
  内容稀疏检测 (字数不足或信息密度低)
    → 最多3次重试 (CHAPTER_JSON_MAX_ATTEMPTS)
    → 每次重新调用LLM生成
    → 全部失败 → 评分函数选出最优部分结果
    → 追加 "数据不足" 警告段落
```

### 2.7 外部依赖

| 依赖 | 用途 | 配置项 |
|------|------|--------|
| OpenAI 兼容 LLM | 报告内容生成 | `REPORT_ENGINE_API_KEY/BASE_URL/MODEL_NAME` |
| Forum LLM | JSON 救援备选 | `FORUM_HOST_API_KEY/BASE_URL/MODEL_NAME` |
| Insight LLM | JSON 救援备选 | `INSIGHT_ENGINE_API_KEY/BASE_URL/MODEL_NAME` |
| Media LLM | JSON 救援备选 | `MEDIA_ENGINE_API_KEY/BASE_URL/MODEL_NAME` |
| WeasyPrint | PDF 导出 | 系统级依赖 |
| Chart.js | HTML 图表渲染 | CDN (内联回退) |
| MathJax | LaTeX 公式渲染 | CDN (内联回退) |

### 2.8 可复用边界

| 组件 | 独立性 | 复用场景 |
|------|--------|---------|
| **5节点流水线** | 完全独立 | 任何 LLM 驱动的长文档生成 |
| **IR Schema + Validator** | 完全独立 | 结构化内容的中性表示层 |
| **HTMLRenderer** | 完全独立 | IR → 交互式 HTML 渲染 |
| **ChapterGenerationNode** | 独立 | 单章节 LLM 生成 + JSON 解析 + 校验 |
| **Checkpoint/Resume** | 完全独立 | 长任务的断点恢复模式 |
| **Flask Interface (SSE)** | 独立 | 报告生成任务的 REST API 参考 |
| **跨引擎 LLM 救援** | 可提取 | 多 LLM 降级链模式 |
| **LLMClient** | 完全独立 | OpenAI 兼容客户端封装 |

### 2.9 复用注意事项

1. **IR 层是核心**：任何复用场景都应保留 IR 中间表示，它解耦了生成与渲染，支持多格式输出
2. **模板系统可定制**：`report_template/` 目录下的 Markdown 模板可自由替换，影响报告结构
3. **Chart.js 校验修复**：HTMLRenderer 内含 ChartValidator + ChartRepairer，处理 LLM 生成的无效图表配置
4. **流式输出**：ChapterGenerationNode 支持 SSE 推送，复用时如不需要实时可简化为批量模式
5. **原子写入**：Checkpoint 使用 tempfile + rename，防止崩溃导致数据损坏
6. **字数预算**：总目标 ~40000 字，可根据场景调整 WordBudgetNode 的提示词

---

## 三、跨组件交互关系

```
MindSpider (采集) ──数据──> PostgreSQL <──查询── InsightEngine
                                     <──查询── MediaEngine
                                     <──查询── QueryEngine
                                           │
                                           v
                                    3× Streamlit 报告 + logs
                                           │
                                           v
                                   ReportEngine (生成)
                                           │
                                           v
                                    final_reports/*.html
```

MindSpider 和 ReportEngine **不直接交互**，通过 PostgreSQL 和文件系统间接连接：
- MindSpider 写入数据库 → 分析引擎读取 → 生成报告 → ReportEngine 消费
- 两者可完全独立复用，无代码级依赖
