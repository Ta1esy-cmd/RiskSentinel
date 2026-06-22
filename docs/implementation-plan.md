# 智舆哨兵 — 完整实施方案（v2）

> 严格按照 `初步设计思路.md` 和 `总体流程概述.md` 的架构构建。
> 基于 BettaFish + news-agent 实际代码，所有设计均可直接落地。
> news-agent 按「谣言检测 / 网络暴力 / 妄评妄议」三个版块重构，去除不必要内容。

---

## 一、news-agent 重构：保留与移除

### 1.1 保留并复用的代码

| 来源文件 | 保留内容 | 复用去向 |
|---------|---------|---------|
| `news-agent/tools/base.py` | `BaseTool` 抽象类 | 三个引擎的事实核查工具基类 |
| `news-agent/tools/registry.py` | `ToolRegistry` 注册机制 | 工具管理 |
| `news-agent/tools/baidu_search.py` | 百度搜索爬虫 | 谣言引擎 Lv3 事实校验 |
| `news-agent/tools/bing_search.py` | Bing 搜索爬虫 | 谣言引擎 Lv3 事实校验 |
| `news-agent/tools/piyao_scraper.py` | 中国互联网联合辟谣平台 | 谣言引擎 Lv3 权威事实源 |
| `news-agent/tools/jiaozhen_scraper.py` | 腾讯较真查证 | 谣言引擎 Lv3 权威事实源 |
| `news-agent/tools/knowledge_graph.py` | 百科/知道/维基/政府搜索 | 谣言引擎 Lv3 知识图谱 |
| `news-agent/config/credibility.py` | 32 个信源可信度评分 | 谣言引擎 Lv1 信源初筛 |
| `news-agent/agent/core.py::parse_json_response()` | JSON 解析工具函数 | 所有引擎的 LLM 输出解析 |

### 1.2 移除的内容

| 移除内容 | 原因 |
|---------|------|
| `analysis/narrative_analyzer.py` | 不属于三个引擎架构，其提示词思路可融入谣言引擎 |
| `analysis/emotional_detector.py` | 情感检测拆分到网络暴力和妄评妄议引擎 |
| `analysis/ethnic_unity_checker.py` | 合并到妄评妄议引擎的合规规则库 |
| `analysis/depth_evaluator.py` | 不属于三个引擎架构，完全移除 |
| `analysis/cyberbullying_detector.py` | 用网络暴力引擎的四级链路替代 |
| `analysis/base.py` (BaseAnalyzer) | 用新的 `BaseDetectionEngine` 替代 |
| `agent/state.py` 全部 9 个模型 | 用三个引擎各自的输出模型替代 |
| `agent/pipeline.py` 7 步管道 | 用三引擎并行 + 决策树替代 |
| `agent/core.py` (RumorDetectionAgent) | 用三个独立引擎替代 |
| `ui/gradio_app.py` | 用 Vue3 前端替代 |
| `api/routes/rumor.py` | 用 Flask Blueprint 替代 |
| `api/app.py`, `api/store.py` | 用 BettaFish 的 Flask 服务替代 |
| `report/` 全部 | 用 BettaFish ReportEngine 替代 |
| `cli/` 全部 | 不需要 |
| `run.py` | 不需要 |
| `config/settings.py` | 合并到 BettaFish config.py |
| `config/prompts.py` | 拆分到三个引擎各自的 prompts |
| `config/examples.py` | 融入各引擎的 few-shot |
| `zai-sdk` 依赖 | 替换为 `openai`（DeepSeek 兼容） |

---

## 二、整体架构

### 2.1 数据流

```
┌────────────────────────────────────────────────────────────────┐
│  用户提交任务 (topic + 参数)                                     │
└───────────────────────┬────────────────────────────────────────┘
                        ▼
┌────────────────────────────────────────────────────────────────┐
│  Stage 1: 数据采集 (复用 BettaFish)                             │
│  MindSpider → PostgreSQL 7张内容表 + 7张评论表                   │
│  或 QueryAgent → Tavily 外部搜索                                │
└───────────────────────┬────────────────────────────────────────┘
                        ▼
┌────────────────────────────────────────────────────────────────┐
│  Stage 2: 数据预处理                                            │
│  从 DB 拉取 → 去重/去广告/繁简转换/分段 → 标准化数据条            │
│  复用 InsightEngine/utils/db.py 的 fetch_all                    │
└───────────────────────┬────────────────────────────────────────┘
                        ▼
┌────────────────────────────────────────────────────────────────┐
│  Stage 3: 三引擎并行检测 (核心自研)                              │
│                                                                │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────────┐ │
│  │ 谣言检测引擎  │  │ 网络暴力引擎  │  │ 妄评妄议检测引擎      │ │
│  │ 4级链路       │  │ 4级链路       │  │ 4级链路               │ │
│  └──────┬───────┘  └──────┬───────┘  └──────────┬───────────┘ │
│         └────────────┬────┴──────────────────────┘             │
│                      ▼                                         │
│            标签融合 + 置信度校准                                  │
└───────────────────────┬────────────────────────────────────────┘
                        ▼
┌────────────────────────────────────────────────────────────────┐
│  Stage 4: 决策树 → 高/中/低风险                                  │
│  结果 + 标签写入 PostgreSQL                                     │
└───────────────────────┬────────────────────────────────────────┘
                        ▼
┌────────────────────────────────────────────────────────────────┐
│  Stage 5: 分级报告 (复用 BettaFish ReportEngine)                │
│  高风险 → 专项管控报告  中风险 → 提示简报  低风险 → 基础简报      │
└────────────────────────────────────────────────────────────────┘
```

### 2.2 目录结构

```
bettaFish_all/
├── RiskDetectionEngine/                       # 新建：风险检测引擎
│   ├── __init__.py
│   ├── config.py                              # 引擎配置
│   │
│   ├── llm/                                   # LLM 客户端
│   │   ├── __init__.py
│   │   └── client.py                          # 复用 BettaFish 的 OpenAI 模式
│   │
│   ├── engines/                               # 三个检测引擎
│   │   ├── __init__.py
│   │   ├── base.py                            # BaseDetectionEngine 四级链路基类
│   │   │
│   │   ├── rumor/                             # 谣言检测引擎
│   │   │   ├── __init__.py
│   │   │   ├── engine.py                      # RumorDetectionEngine
│   │   │   ├── source_rules.py                # Lv1: 信源黑白名单规则
│   │   │   ├── semantic_check.py              # Lv2: LLM 语义虚假性检测
│   │   │   ├── fact_verify.py                 # Lv3: 事实校验 (知识图谱+辟谣)
│   │   │   ├── propagation.py                 # Lv4: 传播特征校准
│   │   │   └── prompts.py                     # 谣言检测专用 prompt
│   │   │
│   │   ├── cyberbullying/                     # 网络暴力检测引擎
│   │   │   ├── __init__.py
│   │   │   ├── engine.py                      # CyberbullyingDetectionEngine
│   │   │   ├── target_detect.py               # Lv1: 攻击目标识别
│   │   │   ├── dictionary.py                  # Lv2: 三级攻击性词典
│   │   │   ├── context_check.py               # Lv3: LLM 上下文语义检测
│   │   │   ├── cumulative.py                  # Lv4: 情感极端性+累计攻击校准
│   │   │   └── prompts.py                     # 网暴检测专用 prompt
│   │   │
│   │   └── improper_speech/                   # 妄评妄议检测引擎
│   │       ├── __init__.py
│   │       ├── engine.py                      # ImproperSpeechEngine
│   │       ├── compliance_rules.py            # Lv1: 法律法规合规规则库
│   │       ├── topic_classify.py              # Lv2: 敏感话题分类
│   │       ├── stance_detect.py               # Lv3: 立场与恶意程度检测
│   │       ├── context_calibrate.py           # Lv4: 历史行为语境校准
│   │       └── prompts.py                     # 妄评妄议检测专用 prompt
│   │
│   ├── fusion/                                # 标签融合 + 置信度校准
│   │   ├── __init__.py
│   │   └── tag_fusion.py
│   │
│   ├── decision/                              # 决策树
│   │   ├── __init__.py
│   │   └── decision_tree.py
│   │
│   ├── db/                                    # 数据库读写
│   │   ├── __init__.py
│   │   ├── accessor.py                        # 从 DB 拉取待检测数据
│   │   └── schema.sql                         # 风险检测相关表结构
│   │
│   ├── tools/                                 # 搜索工具 (从 news-agent 保留)
│   │   ├── __init__.py
│   │   ├── base.py                            # BaseTool (news-agent 原样)
│   │   ├── registry.py                        # ToolRegistry (news-agent 原样)
│   │   ├── baidu_search.py                    # (news-agent 原样)
│   │   ├── bing_search.py                     # (news-agent 原样)
│   │   ├── piyao_scraper.py                   # (news-agent 原样)
│   │   ├── jiaozhen_scraper.py                # (news-agent 原样)
│   │   └── knowledge_graph.py                 # (news-agent 原样)
│   │
│   ├── credibility.py                         # 信源可信度 (news-agent 原样)
│   │
│   ├── agent.py                               # RiskDetectionAgent 主编排
│   ├── state.py                               # 统一数据模型
│   └── flask_interface.py                     # Flask Blueprint API
│
├── ReportEngine/report_template/              # 新增 3 个风险报告模板
│   ├── 舆情风险专项管控报告模板.md
│   ├── 舆情风险提示简报模板.md
│   └── 常规舆情风险分析简报模板.md
│
├── frontend/                                  # Vue3 + AntV G6 前端
│   └── ... (结构同前一版方案)
│
├── app.py                                     # 修改：注册 Blueprint
├── config.py                                  # 修改：新增配置
└── .env                                       # 修改：新增环境变量
```

---

## 三、数据库设计

### 3.1 新增表结构

```sql
-- ============================================================
-- 风险检测任务表
-- ============================================================
CREATE TABLE risk_detection_tasks (
    task_id         VARCHAR(16) PRIMARY KEY,
    topic           TEXT NOT NULL,                    -- 分析主题/关键词
    status          VARCHAR(20) DEFAULT 'pending',    -- pending/running/completed/error
    total_items     INTEGER DEFAULT 0,                -- 待检测内容总条数
    processed_items INTEGER DEFAULT 0,                -- 已处理条数
    high_risk_count INTEGER DEFAULT 0,
    medium_risk_count INTEGER DEFAULT 0,
    low_risk_count INTEGER DEFAULT 0,
    risk_level      VARCHAR(10),                      -- high/medium/low
    risk_color      VARCHAR(10),                      -- red/yellow/green
    rule_matched    TEXT,                              -- 匹配的判定规则
    report_triggered BOOLEAN DEFAULT FALSE,
    report_task_id  VARCHAR(64),                      -- 关联的 ReportEngine task_id
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    completed_at    TIMESTAMP
);

-- ============================================================
-- 单条内容检测结果表（核心表：存储每条内容的标签和置信度）
-- ============================================================
CREATE TABLE risk_detection_results (
    id              SERIAL PRIMARY KEY,
    task_id         VARCHAR(16) NOT NULL REFERENCES risk_detection_tasks(task_id),
    source_table    VARCHAR(100),                     -- 原始数据来源表名
    source_id       VARCHAR(128),                     -- 原始数据记录 ID
    content_text    TEXT,                              -- 待检测文本（脱敏截断至500字）
    platform        VARCHAR(50),                       -- 来源平台

    -- 三个引擎的置信度
    rumor_confidence        FLOAT DEFAULT 0.0,         -- 谣言置信度 0-1
    cyberbullying_confidence FLOAT DEFAULT 0.0,        -- 网暴置信度 0-1
    improper_confidence     FLOAT DEFAULT 0.0,         -- 妄评妄议置信度 0-1

    -- 融合后标签
    risk_tags           JSONB DEFAULT '[]',            -- 触发的风险标签列表 ["谣言","网络暴力"]
    dominant_tag        VARCHAR(20),                   -- 主导标签（优先级：妄评妄议>谣言>网络暴力）
    overall_harmfulness FLOAT DEFAULT 0.0,             -- 综合危害性 0-1

    -- 判定详情
    violation_segments  JSONB DEFAULT '[]',            -- 违规片段高亮 [{"text":"...","reason":"..."}]
    judgment_basis      TEXT,                           -- 判定核心依据
    verdict             VARCHAR(20),                    -- 极高风险/高风险/中风险/低风险

    -- 三个引擎的原始输出（JSON）
    rumor_detail        JSONB,                          -- 谣言引擎完整输出
    cyberbullying_detail JSONB,                         -- 网暴引擎完整输出
    improper_detail     JSONB,                          -- 妄评引擎完整输出

    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_risk_results_task ON risk_detection_results(task_id);
CREATE INDEX idx_risk_results_tag ON risk_detection_results USING gin(risk_tags);
CREATE INDEX idx_risk_results_harm ON risk_detection_results(overall_harmfulness);

-- ============================================================
-- 攻击性词典表（网络暴力引擎使用）
-- ============================================================
CREATE TABLE risk_dictionaries (
    id          SERIAL PRIMARY KEY,
    category    VARCHAR(50) NOT NULL,       -- 'severe_abuse' / 'personal_attack' / 'sarcasm' / 'pii_pattern'
    word        TEXT NOT NULL,
    level       INTEGER DEFAULT 1,          -- 1=严重 2=人身攻击 3=阴阳怪气
    init_score  FLOAT DEFAULT 0.5,          -- 触发后的初始置信度
    enabled     BOOLEAN DEFAULT TRUE
);

-- ============================================================
-- 合规规则库表（妄评妄议引擎使用）
-- ============================================================
CREATE TABLE compliance_rules (
    id              SERIAL PRIMARY KEY,
    rule_type       VARCHAR(50) NOT NULL,   -- 'hero_defamation' / 'sedition' / 'agency_smear' / 'policy_distortion'
    pattern         TEXT NOT NULL,           -- 正则表达式或关键词
    description     TEXT,
    forced_score    FLOAT DEFAULT 0.9,      -- 触发后直接赋予的置信度
    enabled         BOOLEAN DEFAULT TRUE
);

-- ============================================================
-- 风险决策结果表
-- ============================================================
CREATE TABLE risk_decisions (
    id              SERIAL PRIMARY KEY,
    task_id         VARCHAR(16) NOT NULL REFERENCES risk_detection_tasks(task_id),
    risk_level      VARCHAR(10) NOT NULL,    -- high/medium/low
    risk_level_cn   VARCHAR(20),             -- 高风险/中风险/低风险
    risk_color      VARCHAR(10),             -- red/yellow/green
    trigger_report  BOOLEAN DEFAULT FALSE,
    report_type     VARCHAR(20),             -- full/brief/summary
    rule_matched    TEXT,
    high_risk_ratio FLOAT,
    category_summary JSONB,                  -- {"谣言":5,"网络暴力":3,...}
    top_platforms   JSONB,                   -- {"weibo":8,"xhs":3,...}
    suggestions     JSONB,                   -- ["建议1","建议2",...]
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

### 3.2 写入时机

1. **`risk_detection_tasks`**：任务创建时写入，进度实时更新
2. **`risk_detection_results`**：每条内容检测完成后立即写入（并发安全）
3. **`risk_decisions`**：决策树执行后写入
4. `risk_dictionaries` / `compliance_rules`：系统初始化时从配置文件加载到数据库

---

## 四、三个检测引擎详细设计

每个引擎统一实现四级链路：**规则初筛 → LLM 深度检测 → 事实/语境校验 → 特征校准**。

### 4.1 引擎基类

```python
# 文件: RiskDetectionEngine/engines/base.py

from abc import ABC, abstractmethod
from dataclasses import dataclass
from ..llm.client import LLMClient
from ..state import StandardInput, EngineOutput


@dataclass
class EngineOutput:
    """三个引擎的统一输出格式"""
    engine_name: str                   # "rumor" / "cyberbullying" / "improper_speech"
    confidence: float                  # 0-1 最终置信度
    triggered: bool                    # 是否超过触发阈值
    level1_result: dict                # 第一级输出
    level2_result: dict                # 第二级输出
    level3_result: dict                # 第三级输出
    level4_result: dict                # 第四级输出
    violation_segments: list[dict]     # [{"text":"...", "reason":"..."}]
    judgment_basis: str                # 判定依据文字
    raw_output: dict                   # 完整原始输出（存入数据库 detail 字段）


class BaseDetectionEngine(ABC):
    """四级检测链路基类"""

    def __init__(self, llm_client: LLMClient, config: dict):
        self.llm = llm_client
        self.config = config
        self.threshold = config.get("threshold", 0.7)

    async def detect(self, input_data: StandardInput) -> EngineOutput:
        """执行完整的四级检测链路"""
        # Lv1: 规则初筛（纯规则，不调 LLM，快速过滤）
        lv1 = await self.level1_rule_filter(input_data)
        if lv1.get("skip", False):
            # 规则明确判定为安全，跳过后续检测
            return self._build_safe_result(lv1)

        # Lv2: LLM 深度检测
        lv2 = await self.level2_llm_detect(input_data, lv1)

        # Lv3: 事实/语境校验
        lv3 = await self.level3_context_verify(input_data, lv1, lv2)

        # Lv4: 特征校准
        lv4 = self.level4_calibration(input_data, lv1, lv2, lv3)

        # 合成最终置信度
        confidence = self._fuse_confidence(lv1, lv2, lv3, lv4)
        triggered = confidence >= self.threshold

        return EngineOutput(
            engine_name=self.engine_name,
            confidence=confidence,
            triggered=triggered,
            level1_result=lv1,
            level2_result=lv2,
            level3_result=lv3,
            level4_result=lv4,
            violation_segments=self._extract_violations(lv2, lv3),
            judgment_basis=self._build_judgment(lv1, lv2, lv3, lv4),
            raw_output={"lv1": lv1, "lv2": lv2, "lv3": lv3, "lv4": lv4}
        )

    @property
    @abstractmethod
    def engine_name(self) -> str: ...

    @abstractmethod
    async def level1_rule_filter(self, data: StandardInput) -> dict: ...

    @abstractmethod
    async def level2_llm_detect(self, data: StandardInput, lv1: dict) -> dict: ...

    @abstractmethod
    async def level3_context_verify(self, data: StandardInput, lv1: dict, lv2: dict) -> dict: ...

    @abstractmethod
    def level4_calibration(self, data: StandardInput, lv1: dict, lv2: dict, lv3: dict) -> dict: ...

    def _fuse_confidence(self, lv1, lv2, lv3, lv4) -> float:
        """
        四级置信度融合公式（设计文档规格）：
        - Lv1 给出初始基线分数
        - Lv2 LLM 给出语义置信度（权重 0.5）
        - Lv3 事实/语境校验给出调整值（权重 0.3）
        - Lv4 特征校准给出微调（权重 0.2）
        """
        base = lv1.get("initial_score", 0.3)
        semantic = lv2.get("confidence", 0.0)
        context_adj = lv3.get("adjustment", 0.0)
        calibrate = lv4.get("adjustment", 0.0)

        fused = base * 0.2 + semantic * 0.5 + context_adj * 0.3 + calibrate * 0.2
        return min(max(fused, 0.0), 1.0)

    def _build_safe_result(self, lv1: dict) -> EngineOutput:
        return EngineOutput(
            engine_name=self.engine_name,
            confidence=lv1.get("initial_score", 0.1),
            triggered=False,
            level1_result=lv1,
            level2_result={}, level3_result={}, level4_result={},
            violation_segments=[], judgment_basis="规则初筛未触发",
            raw_output={"lv1": lv1}
        )

    def _extract_violations(self, lv2: dict, lv3: dict) -> list[dict]:
        segments = []
        for seg in lv2.get("suspicious_segments", []):
            segments.append(seg)
        for seg in lv3.get("conflict_segments", []):
            segments.append(seg)
        return segments

    def _build_judgment(self, lv1, lv2, lv3, lv4) -> str:
        parts = []
        if lv1.get("rule_matched"):
            parts.append(f"规则初筛: {lv1['rule_matched']}")
        if lv2.get("reasoning"):
            parts.append(f"语义检测: {lv2['reasoning'][:200]}")
        if lv3.get("evidence"):
            parts.append(f"事实校验: {lv3['evidence'][:200]}")
        if lv4.get("calibration_note"):
            parts.append(f"特征校准: {lv4['calibration_note']}")
        return " | ".join(parts) if parts else "未触发风险"
```

### 4.2 谣言检测引擎

#### Lv1: 信源可信度初筛（纯规则）

```python
# 文件: RiskDetectionEngine/engines/rumor/source_rules.py

from ...credibility import get_credibility_score

# 权威信源白名单 → 初始置信度 0.1
WHITELIST_DOMAINS = [
    "gov.cn", "xinhuanet.com", "people.com.cn", "cctv.com",
    "china.com.cn", "cnr.cn", "ce.cn", "gmw.cn"
]

# 风险信源特征 → 初始置信度 0.6
RISK_SIGNALS = ["营销号", "自媒体", "爆料", "内幕消息", "独家揭秘"]


def level1_source_check(source_name: str, url: str, author_info: dict) -> dict:
    """
    纯规则，不调 LLM。
    复用 news-agent 的 credibility.py 评分机制。
    """
    credibility = get_credibility_score(source_name, url)

    # 白名单信源降权
    for domain in WHITELIST_DOMAINS:
        if domain in url:
            return {
                "initial_score": 0.1,
                "rule_matched": f"权威信源白名单({domain})",
                "skip": True,
                "source_level": "authoritative"
            }

    # 风险信号升权
    author_name = author_info.get("nickname", "")
    is_certified = author_info.get("verified", False)
    if not is_certified:
        for signal in RISK_SIGNALS:
            if signal in author_name:
                return {
                    "initial_score": 0.6,
                    "rule_matched": f"风险信源特征({signal})",
                    "skip": False,
                    "source_level": "risky"
                }

    # 普通信源
    return {
        "initial_score": 0.3,
        "rule_matched": "普通信源",
        "skip": False,
        "source_level": "normal",
        "credibility": credibility
    }
```

#### Lv2: LLM 语义虚假性检测

```python
# 文件: RiskDetectionEngine/engines/rumor/semantic_check.py

RUMOR_SEMANTIC_PROMPT = """你是一个专业的虚假信息检测专家。请分析以下文本是否存在谣言特征。

检测维度：
1. 不实爆料：是否包含无法验证的"内部消息"、"独家爆料"等
2. 无依据传言：是否缺乏可靠信息源支撑
3. 虚假因果：是否存在不合逻辑的因果关系
4. 伪造数据：是否包含可能被伪造的数据/截图描述
5. 夸大其词：是否使用极端化表述（"震惊"、"速转"、"100%确证"）

待分析文本：
{text}

请严格按以下 JSON 格式输出：
{{
    "is_rumor_likelihood": 0.0-1.0,
    "suspicious_segments": [{{"text": "违规片段原文", "reason": "判定原因"}}],
    "dimension_scores": {{
        "unverified_claim": 0.0-1.0,
        "baseless_rumor": 0.0-1.0,
        "false_causality": 0.0-1.0,
        "fabricated_data": 0.0-1.0,
        "exaggeration": 0.0-1.0
    }},
    "confidence": 0.0-1.0,
    "reasoning": "检测推理过程（200字以内）"
}}"""


async def level2_semantic_check(llm_client, text: str, lv1: dict) -> dict:
    """调用 DeepSeek 进行语义虚假性检测"""
    prompt = RUMOR_SEMANTIC_PROMPT.format(text=text[:2000])
    response = await llm_client.ainvoke(
        system_prompt="你是专业的内容风险分析专家。严格按照JSON格式输出，不要输出其他内容。",
        user_prompt=prompt,
        temperature=0.1
    )
    parsed = llm_client.parse_json_response(response)
    if not parsed:
        return {"confidence": lv1.get("initial_score", 0.3), "suspicious_segments": [], "reasoning": "LLM输出解析失败"}
    return parsed
```

#### Lv3: 事实校验（复用 news-agent 的搜索工具）

```python
# 文件: RiskDetectionEngine/engines/rumor/fact_verify.py

from ...tools.registry import ToolRegistry

FACT_VERIFY_PROMPT = """你是事实核查专家。以下是原始内容和搜索到的事实依据。

原始内容：{text}

搜索到的事实依据：
{evidence}

请判断原始内容是否与事实依据一致。

请严格按以下 JSON 格式输出：
{{
    "fact_conflict": true/false,
    "conflict_segments": [{{"text": "冲突片段", "fact": "对应事实"}}],
    "adjustment": -0.3到+0.3的调整值（正数=更可能是谣言，负数=更可能不是），
    "evidence_summary": "事实依据摘要（200字以内）"
}}"""


async def level3_fact_verify(llm_client, text: str, lv1: dict, lv2: dict, tools: ToolRegistry) -> dict:
    """
    使用 news-agent 保留的搜索工具进行事实核查：
    - piyao_search: 查辟谣平台
    - jiaozhen_search: 查腾讯较真
    - knowledge_graph: 查百科知识
    - baidu_search / bing_search: 通用搜索
    """
    # 提取关键词进行搜索
    search_query = text[:100]
    evidence_parts = []

    for tool_name in ["piyao_search", "jiaozhen_search", "knowledge_graph", "baidu_search"]:
        tool = tools.get(tool_name)
        if tool:
            try:
                result = await tool.run(query=search_query)
                if result:
                    evidence_parts.append(f"[{tool_name}]\n{result[:500]}")
            except Exception:
                pass

    if not evidence_parts:
        return {"adjustment": 0.0, "evidence": "未搜索到相关事实依据"}

    evidence_text = "\n\n".join(evidence_parts)[:3000]
    prompt = FACT_VERIFY_PROMPT.format(text=text[:1000], evidence=evidence_text)
    response = await llm_client.ainvoke(
        system_prompt="你是事实核查专家。严格按照JSON格式输出。",
        user_prompt=prompt,
        temperature=0.1
    )
    parsed = llm_client.parse_json_response(response)
    return parsed if parsed else {"adjustment": 0.0, "evidence": "LLM输出解析失败"}
```

#### Lv4: 传播特征校准（纯规则）

```python
# 文件: RiskDetectionEngine/engines/rumor/propagation.py

def level4_propagation_calibrate(input_data, lv1: dict, lv2: dict, lv3: dict) -> dict:
    """
    基于传播元数据的规则校准，不调 LLM。
    校准因素：账号等级、互动异常、评论情绪。
    """
    adjustment = 0.0
    notes = []

    metadata = input_data.metadata

    # 因素1：互动异常（高转发低评论 = 疑似水军）
    engagement = metadata.get("engagement", {})
    shares = engagement.get("shares", 0)
    comments = engagement.get("comments", 0)
    if shares > 100 and comments < 5:
        adjustment += 0.05
        notes.append("高转发低评论，疑似水军传播")

    # 因素2： Lv3 事实冲突直接提升
    if lv3.get("fact_conflict"):
        adjustment += 0.1
        notes.append("存在明确事实冲突")

    # 因素3：Lv1 风险信源叠加
    if lv1.get("source_level") == "risky":
        adjustment += 0.05
        notes.append("来源为风险信源")

    return {
        "adjustment": min(adjustment, 0.3),
        "calibration_note": "；".join(notes) if notes else "无特殊校准"
    }
```

#### 引擎主体

```python
# 文件: RiskDetectionEngine/engines/rumor/engine.py

from ..base import BaseDetectionEngine, EngineOutput
from .source_rules import level1_source_check
from .semantic_check import level2_semantic_check
from .fact_verify import level3_fact_verify
from .propagation import level4_propagation_calibrate


class RumorDetectionEngine(BaseDetectionEngine):
    engine_name = "rumor"

    def __init__(self, llm_client, config, tools):
        super().__init__(llm_client, config)
        self.tools = tools  # news-agent 保留的搜索工具

    async def level1_rule_filter(self, data) -> dict:
        return level1_source_check(
            source_name=data.metadata.get("source_name", ""),
            url=data.metadata.get("url", ""),
            author_info=data.metadata.get("author", {})
        )

    async def level2_llm_detect(self, data, lv1) -> dict:
        return await level2_semantic_check(self.llm, data.text, lv1)

    async def level3_context_verify(self, data, lv1, lv2) -> dict:
        return await level3_fact_verify(self.llm, data.text, lv1, lv2, self.tools)

    def level4_calibration(self, data, lv1, lv2, lv3) -> dict:
        return level4_propagation_calibrate(data, lv1, lv2, lv3)
```

### 4.3 网络暴力检测引擎

#### Lv1: 攻击目标识别（规则 + LLM）

```python
# 文件: RiskDetectionEngine/engines/cyberbullying/target_detect.py

TARGET_DETECT_PROMPT = """分析以下文本是否存在攻击对象。

文本：{text}
上下文：{context}

判断：
1. 是否存在明确的攻击对象（特定个人、群体、机构）？
2. 是否属于自嘲、正常吐槽、合理维权？（这些不算网暴）
3. 攻击对象类型是什么？

请严格按以下JSON格式输出：
{{
    "has_target": true/false,
    "is_self_mockery": true/false,
    "target_type": "individual/group/institution/none",
    "target_description": "攻击对象描述（50字以内）",
    "skip": true/false
}}"""


async def level1_target_detect(llm_client, text: str, context: str = "") -> dict:
    """Lv1: 识别攻击目标，过滤自嘲/正常吐槽"""
    prompt = TARGET_DETECT_PROMPT.format(text=text[:1000], context=context[:500])
    response = await llm_client.ainvoke(
        system_prompt="你是网络暴力检测专家。严格按照JSON格式输出。",
        user_prompt=prompt, temperature=0.1
    )
    parsed = llm_client.parse_json_response(response)
    if not parsed:
        return {"has_target": False, "skip": True, "initial_score": 0.1}

    if parsed.get("is_self_mockery") or not parsed.get("has_target"):
        parsed["skip"] = True
        parsed["initial_score"] = 0.1
    else:
        parsed["skip"] = False
        parsed["initial_score"] = 0.3

    return parsed
```

#### Lv2: 三级攻击性词典（纯规则）

```python
# 文件: RiskDetectionEngine/engines/cyberbullying/dictionary.py

import re

# 一级词典：严重侮辱/辱骂/死亡威胁 → 初始置信度 0.9
SEVERE_ABUSE = [
    "去死", "死全家", "不得好死", "人渣", "败类", "畜生",
    "狗东西", "杂种", "贱人", "婊子", "强奸", "杀了你"
]

# 二级词典：人身攻击/贬低/诋毁 → 初始置信度 0.7
PERSONAL_ATTACK = [
    "蠢", "傻逼", "脑残", "白痴", "废物", "垃圾", "丑",
    "恶心", "丢人", "丢脸", "无能", "没用", "垃圾人"
]

# 三级词典：阴阳怪气/嘲讽 → 初始置信度 0.5
SARCASM = [
    "呵呵", "就这", "差不多得了", "别洗了", "怕不是",
    "真的绝了", "笑死", "典", "太经典了", "赢麻了"
]

# PII 正则（人肉搜索检测）
PII_PATTERNS = {
    "phone": r"1[3-9]\d{9}",
    "id_card": r"[1-9]\d{5}(19|20)\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])\d{3}[\dXx]",
    "email": r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}",
}


def level2_dictionary_check(text: str) -> dict:
    """
    纯规则，不调 LLM。
    三级词典匹配 + PII 检测。
    """
    matched_words = {"severe": [], "personal": [], "sarcasm": []}
    max_score = 0.3  # 基线
    pii_found = []

    # 三级词典匹配
    for word in SEVERE_ABUSE:
        if word in text:
            matched_words["severe"].append(word)
            max_score = max(max_score, 0.9)

    for word in PERSONAL_ATTACK:
        if word in text:
            matched_words["personal"].append(word)
            max_score = max(max_score, 0.7)

    for word in SARCASM:
        if word in text:
            matched_words["sarcasm"].append(word)
            max_score = max(max_score, 0.5)

    # PII 检测（人肉搜索）
    for pii_type, pattern in PII_PATTERNS.items():
        matches = re.findall(pattern, text)
        if matches:
            pii_found.append({"type": pii_type, "count": len(matches)})
            max_score = max(max_score, 0.9)  # PII 直接触发高等级

    return {
        "initial_score": max_score,
        "matched_words": matched_words,
        "pii_detected": pii_found,
        "is_pii_exposure": len(pii_found) > 0,
        "severity": "severe" if max_score >= 0.9 else "moderate" if max_score >= 0.7 else "mild"
    }
```

#### Lv3: LLM 上下文语义检测

```python
# 文件: RiskDetectionEngine/engines/cyberbullying/context_check.py

CYBERBULLYING_CONTEXT_PROMPT = """你是网络暴力检测专家。结合上下文分析以下内容是否存在网络暴力。

文本：{text}
上下文（上级内容/评论链）：{context}
攻击目标：{target_info}

检测维度：
1. 直接辱骂：是否包含针对特定目标的直接侮辱性语言
2. 隐性攻击：是否使用讽刺、冷暴力等隐性攻击方式
3. 煽动网暴：是否煽动他人参与攻击
4. 群体欺凌：是否属于针对同一目标的集体攻击行为

请严格按以下JSON格式输出：
{{
    "bullying_likelihood": 0.0-1.0,
    "bullying_type": "direct_abuse/implicit_attack/mob_incitement/group_bullying/none",
    "suspicious_segments": [{{"text": "违规片段原文", "reason": "判定原因"}}],
    "confidence": 0.0-1.0,
    "reasoning": "检测推理过程（200字以内）"
}}"""


async def level3_context_check(llm_client, text: str, context: str, target_info: str, lv2: dict) -> dict:
    """Lv3: LLM 上下文语义深度检测"""
    # 如果 Lv2 词典已经给出高分（如 PII），可以适当降低 LLM 调用要求
    prompt = CYBERBULLYING_CONTEXT_PROMPT.format(
        text=text[:2000], context=context[:500],
        target_info=target_info[:200]
    )
    response = await llm_client.ainvoke(
        system_prompt="你是网络暴力检测专家。严格按照JSON格式输出。",
        user_prompt=prompt, temperature=0.1
    )
    parsed = llm_client.parse_json_response(response)
    return parsed if parsed else {"confidence": lv2.get("initial_score", 0.3), "suspicious_segments": [], "reasoning": "LLM输出解析失败"}
```

#### Lv4: 累计攻击校准（规则 + 可选 LLM）

```python
# 文件: RiskDetectionEngine/engines/cyberbullying/cumulative.py

def level4_cumulative_calibrate(input_data, lv1: dict, lv2: dict, lv3: dict) -> dict:
    """
    累计攻击校准，不调 LLM。
    对同一作者的多条低置信度内容累计提升风险。
    """
    adjustment = 0.0
    notes = []

    # 因素1：PII 人肉搜索直接高分
    if lv2.get("is_pii_exposure"):
        adjustment += 0.15
        notes.append("检测到隐私信息泄露（人肉搜索）")

    # 因素2：严重辱骂词汇叠加
    severe_count = len(lv2.get("matched_words", {}).get("severe", []))
    if severe_count >= 3:
        adjustment += 0.1
        notes.append(f"包含 {severe_count} 个严重辱骂词汇")

    # 因素3：LLM 判定网暴类型为煽动/群体
    bullying_type = lv3.get("bullying_type", "")
    if bullying_type in ("mob_incitement", "group_bullying"):
        adjustment += 0.1
        notes.append(f"检测到{ '煽动网暴' if bullying_type == 'mob_incitement' else '群体欺凌' }行为")

    return {
        "adjustment": min(adjustment, 0.3),
        "calibration_note": "；".join(notes) if notes else "无特殊校准"
    }
```

#### 引擎主体

```python
# 文件: RiskDetectionEngine/engines/cyberbullying/engine.py

from ..base import BaseDetectionEngine
from .target_detect import level1_target_detect
from .dictionary import level2_dictionary_check
from .context_check import level3_context_check
from .cumulative import level4_cumulative_calibrate


class CyberbullyingDetectionEngine(BaseDetectionEngine):
    engine_name = "cyberbullying"

    async def level1_rule_filter(self, data) -> dict:
        context = data.metadata.get("context", "")
        return await level1_target_detect(self.llm, data.text, context)

    async def level2_llm_detect(self, data, lv1) -> dict:
        # 网络暴力的 Lv2 用词典（纯规则），不是 LLM
        return level2_dictionary_check(data.text)

    async def level3_context_verify(self, data, lv1, lv2) -> dict:
        context = data.metadata.get("context", "")
        target_info = lv1.get("target_description", "")
        return await level3_context_check(self.llm, data.text, context, target_info, lv2)

    def level4_calibration(self, data, lv1, lv2, lv3) -> dict:
        return level4_cumulative_calibrate(data, lv1, lv2, lv3)
```

### 4.4 妄评妄议检测引擎

#### Lv1: 法律法规合规规则库（纯规则）

```python
# 文件: RiskDetectionEngine/engines/improper_speech/compliance_rules.py

import re

# 法律法规强制高风险规则（触发直接 ≥ 0.9）
FORCED_HIGH_RISK_RULES = [
    {"pattern": r"英烈|烈士|英雄.*(侮辱|诋毁|抹黑|嘲弄)", "type": "hero_defamation", "desc": "诋毁英烈"},
    {"pattern": r"颠覆|分裂|叛国|卖国", "type": "sedition", "desc": "煽动颠覆"},
    {"pattern": r"国家机关.*?(腐败|无能|黑幕|勾结)", "type": "agency_smear", "desc": "恶意抹黑国家机关"},
    {"pattern": r"政策.*?(阴谋|迫害|愚民|洗脑)", "type": "policy_distortion", "desc": "恶意歪曲政策"},
]

# 敏感领域标记（提升关注权重）
SENSITIVE_AREAS = ["涉军", "涉警", "涉疆", "涉藏", "涉台", "涉港", "民族", "宗教"]


def level1_compliance_check(text: str) -> dict:
    """纯规则，不调 LLM。"""
    forced_triggers = []
    for rule in FORCED_HIGH_RISK_RULES:
        if re.search(rule["pattern"], text):
            forced_triggers.append(rule)

    sensitive_area_found = [area for area in SENSITIVE_AREAS if area in text]

    if forced_triggers:
        return {
            "initial_score": 0.9,
            "skip": False,
            "forced_high_risk": True,
            "triggered_rules": [r["desc"] for r in forced_triggers],
            "rule_matched": "；".join(r["desc"] for r in forced_triggers)
        }

    if sensitive_area_found:
        return {
            "initial_score": 0.4,
            "skip": False,
            "forced_high_risk": False,
            "sensitive_areas": sensitive_area_found,
            "rule_matched": f"涉及敏感领域: {','.join(sensitive_area_found)}"
        }

    return {
        "initial_score": 0.2,
        "skip": False,
        "forced_high_risk": False,
        "sensitive_areas": [],
        "rule_matched": "未触发合规规则"
    }
```

#### Lv2: 敏感话题分类（LLM）

```python
# 文件: RiskDetectionEngine/engines/improper_speech/topic_classify.py

TOPIC_CLASSIFY_PROMPT = """将以下文本分类到最匹配的话题类别。

文本：{text}

类别选项：
1. 政策解读 - 涉及政府政策、法规、改革措施
2. 公共事件 - 涉及社会公共事件、突发事件
3. 公职人员评价 - 涉及对公职人员、政府官员的评价
4. 历史事件 - 涉及历史事件、历史人物评价
5. 民生话题 - 涉及教育、医疗、住房等民生问题
6. 其他 - 不属于以上类别

请严格按以下JSON格式输出：
{{
    "topic": "类别名称",
    "sensitivity": "high/medium/low",
    "confidence": 0.0-1.0
}}"""


async def level2_topic_classify(llm_client, text: str, lv1: dict) -> dict:
    """Lv2: LLM 敏感话题分类"""
    # 如果 Lv1 已强制高风险，简化分类
    if lv1.get("forced_high_risk"):
        return {
            "topic": "合规红线",
            "sensitivity": "high",
            "confidence": 0.95,
            "initial_score": 0.9
        }

    prompt = TOPIC_CLASSIFY_PROMPT.format(text=text[:1000])
    response = await llm_client.ainvoke(
        system_prompt="你是内容合规分析专家。严格按照JSON格式输出。",
        user_prompt=prompt, temperature=0.1
    )
    parsed = llm_client.parse_json_response(response)
    return parsed if parsed else {"topic": "其他", "sensitivity": "low", "confidence": 0.5}
```

#### Lv3: 立场与恶意程度检测（LLM）

```python
# 文件: RiskDetectionEngine/engines/improper_speech/stance_detect.py

STANCE_DETECT_PROMPT = """你是内容合规审查专家。分析以下文本的立场和恶意程度。

文本：{text}
话题分类：{topic}
敏感等级：{sensitivity}

判断标准：
- 正面/中性/负面：属于正常言论范畴，即使是批评也基于事实和理性
- 恶意歪曲：无依据全盘否定、煽动群体对立、引导极端情绪、歪曲事实抹黑

请严格按以下JSON格式输出：
{{
    "stance": "positive/neutral/negative/malicious_distortion",
    "malicious_score": 0.0-1.0,
    "extremism_indicators": ["指标1", "指标2"],
    "suspicious_segments": [{{"text": "违规片段原文", "reason": "判定原因"}}],
    "confidence": 0.0-1.0,
    "reasoning": "推理过程（200字以内）"
}}"""


async def level3_stance_detect(llm_client, text: str, lv1: dict, lv2: dict) -> dict:
    """Lv3: LLM 立场与恶意程度检测"""
    # 非敏感话题且低敏感度，跳过深度检测
    if lv2.get("sensitivity") == "low" and lv2.get("topic") == "其他":
        return {"adjustment": -0.1, "stance": "neutral", "confidence": 0.5}

    prompt = STANCE_DETECT_PROMPT.format(
        text=text[:2000],
        topic=lv2.get("topic", "未知"),
        sensitivity=lv2.get("sensitivity", "low")
    )
    response = await llm_client.ainvoke(
        system_prompt="你是内容合规审查专家。严格按照JSON格式输出。",
        user_prompt=prompt, temperature=0.1
    )
    parsed = llm_client.parse_json_response(response)
    return parsed if parsed else {"adjustment": 0.0, "confidence": 0.5, "stance": "neutral"}
```

#### Lv4: 历史行为语境校准（规则）

```python
# 文件: RiskDetectionEngine/engines/improper_speech/context_calibrate.py

def level4_context_calibrate(input_data, lv1: dict, lv2: dict, lv3: dict) -> dict:
    """Lv4: 基于发布者历史数据的规则校准"""
    adjustment = 0.0
    notes = []

    # 因素1：Lv1 强制高风险规则，直接锁定高分
    if lv1.get("forced_high_risk"):
        adjustment += 0.15
        notes.append(f"触发强制高风险规则: {lv1.get('rule_matched', '')}")

    # 因素2：LLM 判定为恶意歪曲
    if lv3.get("stance") == "malicious_distortion":
        adjustment += 0.1
        notes.append("立场检测判定为恶意歪曲")

    # 因素3：敏感领域叠加
    sensitive_areas = lv1.get("sensitive_areas", [])
    if len(sensitive_areas) >= 2:
        adjustment += 0.05
        notes.append(f"涉及多个敏感领域: {','.join(sensitive_areas)}")

    return {
        "adjustment": min(adjustment, 0.3),
        "calibration_note": "；".join(notes) if notes else "无特殊校准"
    }
```

#### 引擎主体

```python
# 文件: RiskDetectionEngine/engines/improper_speech/engine.py

from ..base import BaseDetectionEngine
from .compliance_rules import level1_compliance_check
from .topic_classify import level2_topic_classify
from .stance_detect import level3_stance_detect
from .context_calibrate import level4_context_calibrate


class ImproperSpeechEngine(BaseDetectionEngine):
    engine_name = "improper_speech"

    async def level1_rule_filter(self, data) -> dict:
        return level1_compliance_check(data.text)

    async def level2_llm_detect(self, data, lv1) -> dict:
        return await level2_topic_classify(self.llm, data.text, lv1)

    async def level3_context_verify(self, data, lv1, lv2) -> dict:
        return await level3_stance_detect(self.llm, data.text, lv1, lv2)

    def level4_calibration(self, data, lv1, lv2, lv3) -> dict:
        return level4_context_calibrate(data, lv1, lv2, lv3)
```

---

## 五、标签融合与置信度校准

```python
# 文件: RiskDetectionEngine/fusion/tag_fusion.py

from ..state import EngineOutput

# 合规权重优先级（设计文档规定）
TAG_PRIORITY = {
    "improper_speech": 3,   # 妄评妄议 > 谣言 > 网络暴力
    "rumor": 2,
    "cyberbullying": 1,
}

TAG_CN = {
    "rumor": "谣言",
    "cyberbullying": "网络暴力",
    "improper_speech": "妄评妄议",
}


class TagFusion:
    def fuse(self, results: dict[str, EngineOutput], threshold: float = 0.7) -> dict:
        """
        标签融合规则（严格对齐设计文档）：
        1. 多标签赋值：任一置信度 ≥ 阈值即标记
        2. 主导标签判定：妄评妄议 > 谣言 > 网络暴力，相同优先级取最高置信度
        """
        tags = []
        tag_details = []

        for engine_name, result in results.items():
            if result.triggered:
                tags.append(engine_name)
                tag_details.append({
                    "tag": TAG_CN[engine_name],
                    "tag_en": engine_name,
                    "confidence": round(result.confidence, 4),
                    "judgment_basis": result.judgment_basis[:200]
                })

        # 主导标签判定
        dominant_tag = None
        if len(tags) == 1:
            dominant_tag = tags[0]
        elif len(tags) > 1:
            # 按合规优先级排序
            dominant_tag = max(tags, key=lambda t: (TAG_PRIORITY.get(t, 0), results[t].confidence))

        # 综合危害性 = 所有触发引擎的置信度加权平均
        triggered_results = [results[t] for t in tags]
        overall_harmfulness = (
            sum(r.confidence for r in triggered_results) / len(triggered_results)
            if triggered_results else 0.0
        )

        return {
            "risk_tags": [TAG_CN[t] for t in tags],
            "risk_tags_en": tags,
            "dominant_tag": TAG_CN.get(dominant_tag, ""),
            "dominant_tag_en": dominant_tag or "",
            "overall_harmfulness": round(overall_harmfulness, 4),
            "tag_details": tag_details,
            "multi_label": len(tags) >= 2
        }
```

---

## 六、决策树

```python
# 文件: RiskDetectionEngine/decision/decision_tree.py

from pydantic import BaseModel
from ..state import EngineOutput
from ..fusion.tag_fusion import TagFusion


class DecisionResult(BaseModel):
    risk_level: str           # "high" / "medium" / "low"
    risk_level_cn: str        # "高风险" / "中风险" / "低风险"
    risk_color: str           # "red" / "yellow" / "green"
    trigger_report: bool      # 是否触发报告生成
    report_type: str          # "full" / "brief" / "summary"
    rule_matched: str         # 匹配的判定规则
    high_risk_count: int
    high_risk_ratio: float
    category_summary: dict
    top_platforms: dict
    suggestions: list[str]


class RiskDecisionTree:
    """
    纯规则引擎，不调 LLM。
    判定规则严格对齐设计文档。
    """

    def __init__(self, threshold: float = 0.7):
        self.threshold = threshold
        self.fusion = TagFusion()

    def evaluate_batch(self, all_results: list[dict]) -> DecisionResult:
        """对一次任务的全量检测结果做决策"""
        total = len(all_results)
        if total == 0:
            return self._build_decision("low", "无检测数据", 0, 0, {}, {}, [])

        # 统计指标
        high_risk_items = [r for r in all_results if r["overall_harmfulness"] >= self.threshold]
        multi_label_items = [r for r in all_results if r.get("multi_label", False)]
        max_harmfulness = max(r["overall_harmfulness"] for r in all_results)
        high_ratio = len(high_risk_items) / total

        # 类别和平台统计
        category_summary = {}
        top_platforms = {}
        for r in all_results:
            for tag in r.get("risk_tags_en", []):
                category_summary[tag] = category_summary.get(tag, 0) + 1
            platform = r.get("platform", "unknown")
            if r["overall_harmfulness"] >= self.threshold:
                top_platforms[platform] = top_platforms.get(platform, 0) + 1

        # === 三级判定规则（设计文档规格）===
        level, rule = self._apply_rules(max_harmfulness, high_ratio, multi_label_items, all_results)

        return self._build_decision(level, rule, len(high_risk_items), high_ratio,
                                     category_summary, top_platforms)

    def _apply_rules(self, max_harm, ratio, multi_items, all_results):
        """按设计文档优先级判定"""

        # ── 高风险 ──
        # 规则1: 单条置信度 ≥ 0.9
        if max_harm >= 0.9:
            return "high", f"单条内容危害性 {max_harm:.2f} ≥ 0.9"

        # 规则2: 高风险占比 ≥ 5%
        if ratio >= 0.05:
            return "high", f"高风险内容占比 {ratio:.1%} ≥ 5%"

        # 规则3: 单条触发 2 类及以上标签
        if multi_items:
            return "high", f"发现 {len(multi_items)} 条内容触发多类风险标签"

        # 规则4: 法律法规强制高风险
        for r in all_results:
            detail = r.get("improper_detail", {})
            if detail.get("lv1", {}).get("forced_high_risk"):
                return "high", "触发法律法规禁止性内容"

        # ── 中风险 ──
        # 规则1: 置信度 0.7-0.9
        if max_harm >= 0.7:
            return "medium", f"单条内容危害性 {max_harm:.2f} 在 0.7-0.9 之间"

        # 规则2: 高风险占比 1%-5%
        if ratio >= 0.01:
            return "medium", f"高风险内容占比 {ratio:.1%} 在 1%-5% 之间"

        # 规则3: 单条触发 1 类标签
        triggered = [r for r in all_results if r.get("risk_tags_en")]
        if triggered:
            return "medium", f"发现 {len(triggered)} 条内容触发风险标签"

        # ── 低风险 ──
        return "low", "全量数据无触发阈值的内容"

    def _build_decision(self, level, rule, high_count, high_ratio,
                         category_summary, top_platforms):
        color_map = {"high": "red", "medium": "yellow", "low": "green"}
        cn_map = {"high": "高风险", "medium": "中风险", "low": "低风险"}
        report_map = {"high": "full", "medium": "brief", "low": "summary"}
        trigger_map = {"high": True, "medium": True, "low": False}

        return DecisionResult(
            risk_level=level,
            risk_level_cn=cn_map[level],
            risk_color=color_map[level],
            trigger_report=trigger_map[level],
            report_type=report_map[level],
            rule_matched=rule,
            high_risk_count=high_count,
            high_risk_ratio=round(high_ratio, 4),
            category_summary=category_summary,
            top_platforms=top_platforms,
            suggestions=self._generate_suggestions(level, category_summary)
        )

    def _generate_suggestions(self, level: str, categories: dict) -> list[str]:
        suggestions = []
        if level == "high":
            suggestions.append("建议立即启动舆情应急预案，成立专项处置小组")
            suggestions.append("对高风险内容进行溯源，联系平台进行内容管控")
            suggestions.append("准备官方回应声明，通过权威渠道发布")
        elif level == "medium":
            suggestions.append("建议持续关注舆情发展态势，做好升级预案")
            suggestions.append("对触发风险的内容进行人工复核")

        if categories.get("rumor", 0) > 0:
            suggestions.append("检测到疑似谣言内容，建议通过辟谣平台发布澄清信息")
        if categories.get("cyberbullying", 0) > 0:
            suggestions.append("检测到网络暴力内容，建议对受害者进行保护并处置施暴账号")
        if categories.get("improper_speech", 0) > 0:
            suggestions.append("检测到不当言论内容，建议上报主管部门审核")
        return suggestions
```

---

## 七、主编排 Agent + 数据库写入

### 7.1 统一数据模型

```python
# 文件: RiskDetectionEngine/state.py

from pydantic import BaseModel
from dataclasses import dataclass


@dataclass
class StandardInput:
    """三条检测引擎的统一输入"""
    source_id: str
    text: str                    # 待检测文本
    source_table: str            # 来源表名
    platform: str                # 来源平台
    metadata: dict               # 元数据（author, url, engagement, context 等）


class ContentRiskRecord(BaseModel):
    """单条内容的最终风险记录（对应数据库 risk_detection_results 表）"""
    task_id: str
    source_table: str
    source_id: str
    content_text: str
    platform: str
    rumor_confidence: float
    cyberbullying_confidence: float
    improper_confidence: float
    risk_tags: list[str]
    dominant_tag: str
    overall_harmfulness: float
    violation_segments: list[dict]
    judgment_basis: str
    verdict: str
    rumor_detail: dict
    cyberbullying_detail: dict
    improper_detail: dict
```

### 7.2 主 Agent

```python
# 文件: RiskDetectionEngine/agent.py

import asyncio
from .engines.rumor.engine import RumorDetectionEngine
from .engines.cyberbullying.engine import CyberbullyingDetectionEngine
from .engines.improper_speech.engine import ImproperSpeechEngine
from .fusion.tag_fusion import TagFusion
from .decision.decision_tree import RiskDecisionTree
from .db.accessor import fetch_content_by_topic, write_detection_result, write_task_status, write_decision
from .llm.client import LLMClient
from .tools.registry import ToolRegistry, setup_default_tools
from .state import StandardInput, ContentRiskRecord


class RiskDetectionAgent:
    def __init__(self, config: dict):
        self.config = config
        self.llm = LLMClient(
            api_key=config["RISK_ENGINE_API_KEY"],
            base_url=config["RISK_ENGINE_BASE_URL"],
            model_name=config["RISK_ENGINE_MODEL_NAME"]
        )
        self.tools = setup_default_tools()  # news-agent 保留的搜索工具

        # 初始化三个引擎
        self.rumor_engine = RumorDetectionEngine(self.llm, config, self.tools)
        self.cyberbullying_engine = CyberbullyingDetectionEngine(self.llm, config)
        self.improper_engine = ImproperSpeechEngine(self.llm, config)

        self.fusion = TagFusion()
        self.decision_tree = RiskDecisionTree(threshold=config.get("threshold", 0.7))

    async def analyze_topic(self, task_id: str, topic: str,
                             max_items: int = 50,
                             progress_callback=None) -> dict:
        """完整的主题风险分析流程"""
        # 1. 从数据库拉取待检测数据
        items = await fetch_content_by_topic(topic, limit=max_items)
        total = len(items)
        await write_task_status(task_id, {"total_items": total, "status": "running"})

        # 2. 逐条进行三引擎并行检测
        all_fusion_results = []
        for i, item in enumerate(items):
            input_data = StandardInput(
                source_id=str(item.get("id", "")),
                text=f"{item.get('title', '')} {item.get('content', '')}",
                source_table=item.get("source_table", ""),
                platform=item.get("source_table", "").split("_")[0],
                metadata=item.get("metadata", {})
            )

            # 三个引擎并行检测
            rumor_result, cyber_result, improper_result = await asyncio.gather(
                self.rumor_engine.detect(input_data),
                self.cyberbullying_engine.detect(input_data),
                self.improper_engine.detect(input_data)
            )

            # 标签融合
            fusion_result = self.fusion.fuse({
                "rumor": rumor_result,
                "cyberbullying": cyber_result,
                "improper_speech": improper_result
            })

            # 构建完整记录
            record = ContentRiskRecord(
                task_id=task_id,
                source_table=input_data.source_table,
                source_id=input_data.source_id,
                content_text=input_data.text[:500],
                platform=input_data.platform,
                rumor_confidence=rumor_result.confidence,
                cyberbullying_confidence=cyber_result.confidence,
                improper_confidence=improper_result.confidence,
                risk_tags=fusion_result["risk_tags"],
                dominant_tag=fusion_result["dominant_tag"],
                overall_harmfulness=fusion_result["overall_harmfulness"],
                violation_segments=(
                    rumor_result.violation_segments +
                    cyber_result.violation_segments +
                    improper_result.violation_segments
                ),
                judgment_basis=fusion_result["tag_details"],
                verdict=self._compute_verdict(fusion_result["overall_harmfulness"]),
                rumor_detail=rumor_result.raw_output,
                cyberbullying_detail=cyber_result.raw_output,
                improper_detail=improper_result.raw_output
            )

            # 写入数据库（每条完成后立即写入）
            await write_detection_result(record.model_dump())
            all_fusion_results.append(record.model_dump())

            # 更新进度
            processed = i + 1
            await write_task_status(task_id, {"processed_items": processed})
            if progress_callback:
                progress_callback(processed, total, record.model_dump())

        # 3. 决策树评估
        decision = self.decision_tree.evaluate_batch(all_fusion_results)
        await write_decision(task_id, decision.model_dump())
        await write_task_status(task_id, {
            "status": "completed",
            "high_risk_count": decision.high_risk_count,
            "risk_level": decision.risk_level,
            "risk_color": decision.risk_color,
            "rule_matched": decision.rule_matched,
            "report_triggered": decision.trigger_report
        })

        return {
            "task_id": task_id,
            "total_items": total,
            "decision": decision.model_dump(),
            "high_risk_items": [r for r in all_fusion_results if r["overall_harmfulness"] >= 0.7]
        }

    def _compute_verdict(self, harmfulness: float) -> str:
        if harmfulness >= 0.9: return "极高风险"
        if harmfulness >= 0.7: return "高风险"
        if harmfulness >= 0.4: return "中风险"
        return "低风险"
```

---

## 八、数据库读写层

```python
# 文件: RiskDetectionEngine/db/accessor.py

# 复用 InsightEngine/utils/db.py 的 fetch_all 函数
from InsightEngine.utils.db import fetch_all
import json


async def fetch_content_by_topic(topic: str, limit: int = 50) -> list[dict]:
    """从 BettaFish 的内容表拉取待检测数据"""
    # 复用 InsightEngine 的 SQL 查询模式
    tables_config = [
        ("bilibili_video", "title", "desc", "nickname", "video_url"),
        ("douyin_aweme", "title", "desc", "nickname", "video_url"),
        ("weibo_note", "title", "content", "nickname", "note_url"),
        ("xhs_note", "title", "desc", "nickname", "note_url"),
        ("kuaishou_video", "title", "desc", "nickname", "video_url"),
        ("zhihu_content", "title", "content", "nickname", "url"),
        ("tieba_note", "title", "content", "author_name", "url"),
    ]

    all_items = []
    per_table = max(limit // len(tables_config), 5)

    for table, title_col, content_col, author_col, url_col in tables_config:
        query = f"""
            SELECT id, '{table}' as source_table,
                   COALESCE({title_col}, '') as title,
                   COALESCE({content_col}, '') as content,
                   COALESCE({author_col}, '') as author,
                   COALESCE({url_col}, '') as url
            FROM "{table}"
            WHERE {title_col} ILIKE :term OR {content_col} ILIKE :term
            ORDER BY id DESC LIMIT :lim
        """
        rows = await fetch_all(query, {"term": f"%{topic}%", "lim": per_table})
        all_items.extend(rows)

    return all_items[:limit]


async def write_detection_result(record: dict):
    """写入单条检测结果"""
    query = """
        INSERT INTO risk_detection_results (
            task_id, source_table, source_id, content_text, platform,
            rumor_confidence, cyberbullying_confidence, improper_confidence,
            risk_tags, dominant_tag, overall_harmfulness,
            violation_segments, judgment_basis, verdict,
            rumor_detail, cyberbullying_detail, improper_detail
        ) VALUES (
            :task_id, :source_table, :source_id, :content_text, :platform,
            :rumor_confidence, :cyberbullying_confidence, :improper_confidence,
            :risk_tags::jsonb, :dominant_tag, :overall_harmfulness,
            :violation_segments::jsonb, :judgment_basis::text, :verdict,
            :rumor_detail::jsonb, :cyberbullying_detail::jsonb, :improper_detail::jsonb
        )
    """
    params = {**record}
    params["risk_tags"] = json.dumps(params.get("risk_tags", []))
    params["violation_segments"] = json.dumps(params.get("violation_segments", []))
    params["judgment_basis"] = json.dumps(params.get("judgment_basis", ""), ensure_ascii=False)
    params["rumor_detail"] = json.dumps(params.get("rumor_detail", {}), ensure_ascii=False)
    params["cyberbullying_detail"] = json.dumps(params.get("cyberbullying_detail", {}), ensure_ascii=False)
    params["improper_detail"] = json.dumps(params.get("improper_detail", {}), ensure_ascii=False)
    await fetch_all(query, params)


async def write_task_status(task_id: str, updates: dict):
    """更新任务状态"""
    set_parts = [f"{k} = :{k}" for k in updates.keys()]
    query = f"UPDATE risk_detection_tasks SET {', '.join(set_parts)} WHERE task_id = :task_id"
    params = {"task_id": task_id, **updates}
    await fetch_all(query, params)


async def write_decision(task_id: str, decision: dict):
    """写入决策结果"""
    query = """
        INSERT INTO risk_decisions (
            task_id, risk_level, risk_level_cn, risk_color,
            trigger_report, report_type, rule_matched,
            high_risk_ratio, category_summary, top_platforms, suggestions
        ) VALUES (
            :task_id, :risk_level, :risk_level_cn, :risk_color,
            :trigger_report, :report_type, :rule_matched,
            :high_risk_ratio, :category_summary::jsonb,
            :top_platforms::jsonb, :suggestions::jsonb
        )
    """
    params = {**decision}
    params["category_summary"] = json.dumps(params.get("category_summary", {}))
    params["top_platforms"] = json.dumps(params.get("top_platforms", {}))
    params["suggestions"] = json.dumps(params.get("suggestions", []))
    await fetch_all(query, params)
```

---

## 九、Flask API（接口设计）

```python
# 文件: RiskDetectionEngine/flask_interface.py
# （Blueprint 模式，参照 ReportEngine/flask_interface.py）

from flask import Blueprint, request, jsonify
import threading, uuid, asyncio

risk_bp = Blueprint('risk_detection', __name__, url_prefix='/api/risk')

_agent = None

def initialize_risk_engine():
    global _agent
    from .config import risk_settings
    from .agent import RiskDetectionAgent
    _agent = RiskDetectionAgent(risk_settings.dict())


@risk_bp.route('/analyze', methods=['POST'])
def start_analysis():
    """POST /api/risk/analyze  启动风险分析"""
    data = request.get_json()
    topic = data.get('topic', '')
    max_items = data.get('max_items', 50)
    if not topic:
        return jsonify({"code": 400, "message": "缺少 topic"}), 400

    task_id = str(uuid.uuid4())[:8]

    # 创建任务记录（写入数据库）
    loop = asyncio.new_event_loop()
    loop.run_until_complete(_create_task(task_id, topic))
    loop.close()

    # 后台线程执行检测
    def run():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            result = loop.run_until_complete(
                _agent.analyze_topic(task_id, topic, max_items)
            )
        except Exception as e:
            loop.run_until_complete(_update_task_error(task_id, str(e)))
        finally:
            loop.close()

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    return jsonify({"code": 200, "data": {"task_id": task_id}})


@risk_bp.route('/status/<task_id>', methods=['GET'])
def get_status(task_id):
    """GET /api/risk/status/<task_id>  查询进度"""
    loop = asyncio.new_event_loop()
    rows = loop.run_until_complete(
        fetch_all("SELECT * FROM risk_detection_tasks WHERE task_id = :tid", {"tid": task_id})
    )
    loop.close()
    if not rows:
        return jsonify({"code": 404}), 404
    return jsonify({"code": 200, "data": dict(rows[0])})


@risk_bp.route('/result/<task_id>', methods=['GET'])
def get_result(task_id):
    """GET /api/risk/result/<task_id>  获取完整结果"""
    loop = asyncio.new_event_loop()
    task_rows = loop.run_until_complete(
        fetch_all("SELECT * FROM risk_detection_tasks WHERE task_id = :tid", {"tid": task_id})
    )
    result_rows = loop.run_until_complete(
        fetch_all("SELECT * FROM risk_detection_results WHERE task_id = :tid ORDER BY overall_harmfulness DESC", {"tid": task_id})
    )
    decision_rows = loop.run_until_complete(
        fetch_all("SELECT * FROM risk_decisions WHERE task_id = :tid", {"tid": task_id})
    )
    loop.close()
    return jsonify({
        "code": 200,
        "data": {
            "task": dict(task_rows[0]) if task_rows else {},
            "results": [dict(r) for r in result_rows],
            "decision": dict(decision_rows[0]) if decision_rows else {}
        }
    })


@risk_bp.route('/result/<task_id>/high-risk', methods=['GET'])
def get_high_risk(task_id):
    """GET /api/risk/result/<task_id>/high-risk  仅返回高风险内容"""
    loop = asyncio.new_event_loop()
    rows = loop.run_until_complete(
        fetch_all(
            "SELECT * FROM risk_detection_results WHERE task_id = :tid AND overall_harmfulness >= 0.7 ORDER BY overall_harmfulness DESC",
            {"tid": task_id}
        )
    )
    loop.close()
    return jsonify({"code": 200, "data": [dict(r) for r in rows]})


@risk_bp.route('/init-schema', methods=['POST'])
def init_schema():
    """POST /api/risk/init-schema  初始化数据库表"""
    import pathlib
    schema_path = pathlib.Path(__file__).parent / "db" / "schema.sql"
    sql = schema_path.read_text(encoding="utf-8")
    loop = asyncio.new_event_loop()
    from sqlalchemy import text
    from InsightEngine.utils.db import get_async_engine
    engine = get_async_engine()
    async def run_sql():
        async with engine.connect() as conn:
            for stmt in sql.split(";"):
                stmt = stmt.strip()
                if stmt:
                    await conn.execute(text(stmt))
            await conn.commit()
    loop.run_until_complete(run_sql())
    loop.close()
    return jsonify({"code": 200, "message": "数据库表创建成功"})
```

---

## 十、对 BettaFish 现有文件的修改

### 10.1 app.py 修改（约 20 行）

```python
# 新增导入
from RiskDetectionEngine.flask_interface import risk_bp, initialize_risk_engine

# 在 create_app 或模块级注册 Blueprint
app.register_blueprint(risk_bp)

# 在 initialize_system_components() 末尾新增
try:
    initialize_risk_engine()
    log_info("RiskDetectionEngine 初始化成功")
except Exception as e:
    log_error(f"RiskDetectionEngine 初始化失败: {e}")
```

### 10.2 config.py 修改（约 6 行）

```python
# 新增
RISK_ENGINE_API_KEY: str = ""
RISK_ENGINE_BASE_URL: str = "https://api.deepseek.com"
RISK_ENGINE_MODEL_NAME: str = "deepseek-chat"
RISK_BATCH_SIZE: int = 10
RISK_MAX_ITEMS: int = 50
RISK_THRESHOLD: float = 0.7
```

### 10.3 .env 新增

```env
# 风险检测引擎
RISK_ENGINE_API_KEY=sk-232efc61925940e18073995451d19280
RISK_ENGINE_BASE_URL=https://api.deepseek.com
RISK_ENGINE_MODEL_NAME=deepseek-chat
```

### 10.4 新增报告模板

在 `ReportEngine/report_template/` 新增 3 个 `.md` 模板（内容同前一版方案）。

---

## 十一、前端（Vue3 + AntV G6）

前端结构同前一版方案，核心不变（5 个画布节点 + 轮询 API + ECharts 雷达图）。

唯一调整：API 端点映射到新的路由：

| 节点 | API |
|------|-----|
| 任务提交 | `POST /api/risk/analyze` |
| 数据采集 | `GET /api/risk/status/<id>` (total_items 字段) |
| 三重检测 | `GET /api/risk/status/<id>` (processed_items / total_items) |
| 智能决策 | `GET /api/risk/result/<id>` (decision 字段) |
| 报告生成 | `POST /api/report/generate` |

---

## 十二、实施步骤

### 阶段 1: 基础搭建（2 天）

1. 创建 `RiskDetectionEngine/` 目录结构
2. 编写 `llm/client.py`（复制 BettaFish 模式）
3. 编写 `state.py` 数据模型
4. 编写 `db/schema.sql` 并创建表
5. 编写 `db/accessor.py` 数据库读写
6. 复制 news-agent 的 `tools/`, `credibility.py`
7. 编写 `config.py`

### 阶段 2: 三个检测引擎（3-4 天）

1. 编写 `engines/base.py` 基类
2. 编写谣言检测引擎 4 级链路（source_rules → semantic_check → fact_verify → propagation）
3. 编写网络暴力引擎 4 级链路（target_detect → dictionary → context_check → cumulative）
4. 编写妄评妄议引擎 4 级链路（compliance_rules → topic_classify → stance_detect → context_calibrate）
5. 单引擎测试（curl 触发，检查数据库写入）

### 阶段 3: 融合 + 决策 + 编排（2 天）

1. 编写 `fusion/tag_fusion.py`
2. 编写 `decision/decision_tree.py`
3. 编写 `agent.py` 主编排
4. 编写 `flask_interface.py` API
5. 修改 `app.py` 注册 Blueprint
6. 端到端测试

### 阶段 4: 报告模板 + 前端画布（3-5 天）

1. 新增 3 个风险报告模板
2. 搭建 Vue3 + AntV G6 前端
3. 实现画布 + API 轮询 + 节点状态同步
4. 实现风险雷达图 + 下钻弹窗

### 阶段 5: 竞赛优化（2 天）

1. 高风险红色预警效果
2. 一键演示模式
3. 大屏适配
4. 边界情况处理
