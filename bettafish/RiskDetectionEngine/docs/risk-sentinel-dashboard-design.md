# 智舆哨兵 风险态势感知大屏设计方案

> 面向 RiskDetectionEngine（四维风险检测）+ EventReportAgent（事件研判）+ GovernanceAgent（治理增强）
> 三大模块的前端大屏改造设计。版本 v1.0 / 2026-06-12。

---

## 一、调研结论：现有资产盘点

### 1.1 三大功能模块及数据源

| 模块 | 角色 | 关键数据产物 | 主接口 |
|---|---|---|---|
| **四维风险检测** | 谣言/网暴/不当言论/隐私泄露四引擎并行检测 + 标签融合 + 决策判定 | 四引擎置信度(0-1)、风险标签(中英文)、综合危害性(0-1)、workflow_trace(4步)、DecisionResult(等级/颜色/建议) | `/api/risk/demo-analyze`、`/analyze`、`/stats/<id>`、`/result/<id>` |
| **事件研判 Agent** | 5 轮 Agent 流式生成舆情演变 + 人物分析 + 子 Agent 计划 | 演变时间线(3-4阶段)、人物报告(角色/证据/风险关注/待核验)、子 Agent 创建计划、风险综合研判、治理动作列表 | `/api/risk/event-report/stream`（SSE） |
| **治理增强 Agent** | 5 轮 Agent 流式生成传播图谱 + 协同检测 + 知识图谱 + 复核处置 | 传播图谱(nodes/edges/categories)、传播路径(4阶段)、协同检测(信号/簇)、知识图谱(entities/relations)、复核队列(P0-P3)、处置记录(5阶段闭环) | `/api/risk/governance-package/stream`（SSE） |

### 1.2 现有可视化（2D ECharts，待大屏化）

- **风险置信度雷达**（`risk_detection.js:1053`，ECharts radar，4 轴：谣言/网暴/不当言论/隐私泄露，max=1）
- **风险标签分布饼图**（`risk_detection.js:1091`，ECharts pie/donut）
- **风险统计柱状图**（`risk_detection.js:1120`，ECharts bar，高/中/低三级）
- **多平台传播图谱**（`risk_detection.js:377`，ECharts graph/force，6 类节点 + 边 + categories）
- **实体-事件知识图谱**（`risk_detection.js:466`，ECharts graph/force，按类型分 symbolSize）
- **平台数据分布饼图**（`risk_detection.js:1179`，7 平台颜色映射）
- **SVG 仪表盘**（`risk_detection.html` 内联 SVG，弧形风险分仪表）
- **Canvas 粒子背景**（`risk_detection.js:1210`，55 个青色粒子 + 连线，全屏固定层）
- **技术栈**：ECharts 5.5.1（CDN）+ 原生 JS + Flask 模板，**无 React/Vue**

### 1.3 现有视觉语言

深色赛博 HUD 风格，**大屏须完整继承这一语言**：

| 类别 | 值 |
|---|---|
| 背景 | `--bg-primary: #0A0E17`、`--bg-secondary: #111827`、`--bg-tertiary: #1E293B` |
| 双霓虹强调 | `--accent-cyan: #00E5FF`（品牌青）、`--accent-purple: #B388FF`（霓虹紫） |
| 状态色 | 绿 `#00E676` / 青 `#00E5FF` / 黄 `#FFD600` / 橙 `#FF9100` / 红 `#FF5252` |
| 边框/辉光 | `--border-color: #1E3A5F`、`--glow-cyan: 0 0 15px rgba(0,229,255,0.3)` |
| 毛玻璃 | `backdrop-filter: blur(8-12px)` + `rgba(17,24,39,0.7)` 背景 |
| 字体 | `Rajdhani`（展示）、`JetBrains Mono`（等宽数据），Google Fonts CDN |
| 动效 | 脉冲呼吸（2s）、渐入上移、进度条扫描线（1.5s）、按钮涟漪（2.5s）、Toast 滑入/滑出 |
| 卡片 | 暗色背景 + 顶部渐变线 `linear-gradient(90deg, transparent, rgba(0,229,255,0.3), transparent)` |
| 四引擎色 | 谣言=橙 `#FF9100`、网暴=红 `#FF5252`、不当言论=紫 `#B388FF`、隐私=绿 `#00E676` |
| 7 平台色 | 微博=红/抖音=青/B站=紫/小红书=橙/快手=黄/知乎=绿/贴吧=灰 |

### 1.4 调研中发现的关键事实

1. **统一数据流**：所有接口均以 `/api/risk` 为前缀，前端 `api()` 函数封装了统一路径和错误处理——大屏可直接复用。
2. **SSE 双段流式**：事件报告流（5 轮 agent_step → report → done）和治理流（5 轮 agent_step → governance → done）可串联，形成 10 轮完整 Agent 链——大屏的"系统思考过程"可视化的现成剧本。
3. **workflow_trace 四步结构**：`normalize_input → parallel_detection → tag_fusion → decision_ready`，每步含状态和引擎触发布尔值——天然适合大屏的流水线进度可视化。
4. **双模式运行**：正式模式缺依赖时自动降级到 local mode，大屏也能独立演示。
5. **传播图谱已有 ECharts 力导向图**：6 类 categories（首发/事件/扩散/二次传播/协同/人物），节点带 risk 和 evidence 字段——3D 化的现成数据结构。
6. **知识图谱已有 entities/relations**：实体按类型（事件/平台/行为/处置/风险/人物/阶段）分 symbolSize——3D 星云化的直接数据源。
7. **复核队列有优先级**：P0-P3 四级，可在大屏上用颜色编码呈现紧急程度。
8. **7 平台数据已有颜色映射**：`_PLATFORM_COLORS` 和 `_PLATFORM_CN`，大屏直接继承。
9. **内容脱敏已兜底**：接口层 `_mask_sensitive_payload` 递归扫描，大屏不会泄露手机号/身份证。

---

## 二、设计理念

### 2.1 一句话定位

> 把"输入文本 → 四维检测 → 标签融合 → 决策判定 → 事件研判 → 治理增强 → 报告导出"的整条链路，
> **投射成一个实时可感知、流程可追溯、风险可交互的指挥中心式态势大屏**，
> 让指挥员一眼看清"什么内容有风险、风险有多高、舆情怎么演变、哪些人被卷入、传播到哪了、该怎么处置"。

### 2.2 三条核心原则

1. **增强而非替换**：大屏是新增的"态势总览层"，复用全部 24 个现有 API 端点，**不新增后端**；现有 5 个 Tab 页面保留，供深度操作和配置。
2. **一图一源**：每个可视化元素都明确映射到一个现有接口字段（见第六节映射表），杜绝"为炫技而无数据的装饰"。
3. **继承视觉语言**：深色霓虹 HUD、四引擎色板、毛玻璃卡片——大屏是现有页面的"升维"，而非另起炉灶。

---

## 三、总体架构

```
┌──────────────────────────────────────────────────────────────┐
│                 Risk Sentinel Dashboard Layer (新增)          │
│  ┌──────────────┐  ┌───────────────┐  ┌──────────────────┐  │
│  │  Scene        │  │ Data Adapter  │  │ HUD Overlay (2D) │  │
│  │  Manager      │◀─│  (SSE+轮询)   │  │ 四轨 + 顶底栏     │  │
│  │  (7 区域)     │  │               │  │                  │  │
│  └────┬─────────┘  └──────┬────────┘  └──────────────────┘  │
│       │ ECharts 5.5.1 + Canvas 动效 + 原生 JS               │
├───────┼────────────────────┼────────────────────────────────┤
│       │  复用现有 api() 封装 (risk_detection.js:58)          │
├───────▼────────────────────▼────────────────────────────────┤
│            Existing REST API Layer (不改动)                   │
│  /api/risk/demo-analyze  /event-report/stream                │
│  /governance-package/stream  /stats  /data-counts  /crawl    │
├─────────────────────────────────────────────────────────────┤
│            Flask Backend (port 5055, 不改动)                  │
│            RiskDetectionEngine Flask Blueprint                │
└─────────────────────────────────────────────────────────────┘
```

**数据适配层**是关键中间件：把各接口的 JSON/SSE 翻译成可视化组件的数据源，负责 SSE 监听、增量更新、本地缓存。与现有 `startEventReport()` / `startGovernancePackage()` 的 SSE 解析逻辑相同，抽取为独立模块。

---

## 四、七大核心可视化区域

大屏分为 7 个常驻可视化区域，布局见第五节。每个区域映射到一个或多个现有接口。

### 区域一：风险态势核心（Risk Core）— ⭐中央焦点

- **概念**：大屏正中央的动态风险球体，代表当前检测目标的整体风险态势。四维检测置信度驱动四条辉光能量弧，综合危害性驱动核心球体色温和脉冲强度。
- **数据**：
  - `/api/risk/demo-analyze` → `results[].fusion_detail.engine_scores`（四引擎 confidence/triggered）
  - `results[].overall_harmfulness`（综合危害性 0-1）
  - `results[].risk_tags[]`（中文标签）
  - `results[].verdict`（风险等级文字）
- **视觉**：
  - 中央发光球体（Canvas 2D 绘制），半径 ∝ `overall_harmfulness`
  - 四条辐射弧线，方向：上(谣言/橙)、右(网暴/红)、下(不当言论/紫)、左(隐私/绿)
  - 弧长 ∝ 各引擎 `confidence`，触发引擎弧线明亮，未触发弧线暗淡
  - 球体颜色随 `verdict` 渐变：低风险=青、中风险=黄、高风险=橙、极高风险=红
  - 球体脉冲频率随 `overall_harmfulness` 递增
  - 球体外围浮动显示 `risk_tags[]` 标签芯片
- **交互**：悬停球体 → 弹出 tooltip 显示四引擎详细分数和 `judgment_basis`

### 区域二：四维检测仪表板（Detection Dashboard）— 左上

- **概念**：四个检测引擎的实时状态面板，每个引擎有独立的 L1-L4 四级链路指示器和置信度进度条。
- **数据**：
  - `/api/risk/demo-analyze` → `results[].workflow_trace[1].engines`（四引擎 triggered 布尔值）
  - `results[].fusion_detail.engine_scores.{engine}.confidence`
  - `results[].{engine}_detail.lv1..lv4`（各级检测细节）
- **视觉**：
  - 4 张竖向卡片（继承四引擎色），每张卡片内：
    - 引擎名 + 置信度大数字（0.xx）
    - L1→L2→L3→L4 四步链路指示器（完成=实心圆+连接线，未完成=空心圆）
    - 置信度进度条（渐变填充，引擎对应色）
    - 触发关键词/证据片段滚动列表（`violation_segments`）
  - 检测运行时链路指示器有扫描动画
- **交互**：点击引擎卡片 → 弹出该引擎的 L1-L4 详细分析弹窗

### 区域三：多平台数据流（Platform Flow）— 右上

- **概念**：7 个社媒平台作为数据源节点，实时展示各平台采集数据量和活跃状态，以及平台与风险内容的关联。
- **数据**：
  - `/api/risk/data-counts` → 7 平台各数据量
  - `/api/risk/platforms` → Cookie 激活状态
  - `/api/risk/crawl/status` → 爬取进度、当前平台、采集统计
  - `results[].fusion_detail.engine_scores` → 可标注各平台关联风险
- **视觉**：
  - 7 个平台节点（圆形图标，继承 7 平台色），排列为弧形
  - 节点大小 ∝ 数据量（`data-counts` 值）
  - Cookie 已激活的平台有绿色光圈，未激活灰色
  - 爬取中平台有脉冲动画 + 流向风险核心的粒子线
  - 每个节点下方显示数据量数字
  - 整体区域有粒子流动效果（复用现有 Canvas 粒子系统思路）
- **交互**：悬停平台节点 → tooltip 显示平台详情（数据量、采集状态、关联风险数）

### 区域四：Agent 工作流轨道（Agent Pipeline）— 底部中央

- **概念**：10 轮 Agent 调用链以流水线/轨道形式展示，实时显示当前 Agent 正在执行的分析步骤。
- **数据**：
  - `/api/risk/event-report/stream` → 5 轮 `agent_step` 事件（round 0-5）
  - `/api/risk/governance-package/stream` → 5 轮 `agent_step` 事件（round 6-10）
- **视觉**：
  - 水平轨道，10 个站点：
    ```
    RiskDetection → DataSource → Timeline → PeopleProfiler → RiskSynthesis
    → ReportWriter → PlatformCollector → PropagationGraph → CoordinationDetector
    → KnowledgeGraph → HumanReview
    ```
  - 已完成站点 = 实心圆 + 绿色光晕 + 完成动画
  - 当前站点 = 脉冲动画 + 青色辉光 + `stage` 文字
  - 未到达站点 = 空心圆 + 暗灰
  - 站点间有能量线连接，已完成段为实线，当前段有粒子流动
  - 当前 Agent 的 `message` 以跑马灯形式显示在轨道下方
- **交互**：点击已完成站点 → 弹出该轮产出的数据摘要

### 区域五：传播图谱（Propagation Graph）— 左下

- **概念**：多平台传播网络以 ECharts 力导向图渲染，展示内容从首发到扩散到二次传播到协同围攻的完整传播路径。
- **数据**：
  - `/api/risk/governance-package/stream` → `governance.propagation_graph`
    - `nodes[]`：id, name, category(6类), symbolSize, risk, evidence
    - `edges[]`：source, target, label, value
    - `categories[]`：["首发", "事件", "扩散", "二次传播", "协同", "人物"]
- **视觉**：
  - 复用现有 `renderPropagationGraph()` 的 ECharts 配置，升级为暗色大屏风格：
    - 节点按 category 着色：首发=白、事件=青、扩散=蓝、二次传播=紫、协同=红、人物=绿
    - 高风险节点有脉冲光晕
    - 边标签显示传播关系（"发布/爆料"、"扩散至"、"评论围攻"等）
  - 新增：传播路径时间线（`propagation_path[]`的 4 阶段），在图谱下方以时间轴形式展示
- **交互**：悬停节点 → tooltip 显示 risk 和 evidence；点击节点 → 高亮相邻节点和边

### 区域六：知识图谱（Knowledge Graph）— 右下

- **概念**：实体-事件-风险的关系网络，展示事件关联的所有实体和关系。
- **数据**：
  - `/api/risk/governance-package/stream` → `governance.knowledge_graph`
    - `entities[]`：id, name, type(事件/平台/行为/处置/风险/人物/阶段), risk
    - `relations[]`：source, target, relation
- **视觉**：
  - 复用现有 `renderKnowledgeGraph()` 的 ECharts 配置，升级为暗色大屏风格：
    - 实体按 type 着色，symbolSize 分级（事件=58, 人物=42, 其他=34）
    - 关系线带 relation 标签
  - 新增：节点风险等级用光晕颜色表示
- **交互**：悬停实体 → tooltip 显示 type 和 risk；双击 → 高亮相邻子图

### 区域七：治理闭环面板（Governance Panel）— 右侧栏

- **概念**：从复核队列到处置闭环的全流程状态面板，展示治理工作的实时进度。
- **数据**：
  - `/api/risk/governance-package/stream` → `governance.review_queue[]`（P0-P3 优先级）
  - `governance.disposal_records[]`（处置动作/状态/Owner）
  - `governance.closed_loop.stages[]`（8 阶段闭环）
  - `/api/risk/review/update`、`/api/risk/disposal/update`（状态更新）
- **视觉**：
  - 闭环进度条：8 个阶段水平排列（采集→检测→图谱→协同→知识图谱→复核→处置→报告），已完成=实心绿，当前=脉冲青，未到=暗灰
  - 复核队列卡片列表：每项显示优先级色标(P0=红/P1=橙/P2=黄/P3=灰)、类型、目标、状态
  - 处置记录卡片列表：每项显示动作、状态、负责 Agent
  - 导出按钮（Word/PDF），状态可交互更新
- **交互**：点击复核项 → 弹出详情 + 可执行确认/标记误报/转交；点击处置项 → 更新状态

---

## 五、大屏布局（指挥中心式）

```
┌─────────────────────────────────────────────────────────────────────┐
│  TOP BAR: RISK SENTINEL │ 风险等级徽章 │ 综合危害性 │ 时钟 │ ONLINE │
├──────────────┬─────────────────────────────────────┬────────────────┤
│              │                                     │                │
│   LEFT TOP   │                                     │   RIGHT TOP    │
│   四维检测    │         CENTRAL CANVAS              │   多平台数据流  │
│   仪表板     │         风险态势核心                  │   (7平台节点)   │
│   (4引擎卡)  │         (动态风险球体)                │                │
│              │         + 风险标签浮动                │                │
│              │                                     │                │
├──────────────┤                                     ├────────────────┤
│              │                                     │                │
│   LEFT BOT   │                                     │   RIGHT BOT    │
│   传播图谱    │                                     │   知识图谱      │
│   (ECharts)  │                                     │   (ECharts)    │
│              │                                     │                │
│              │                                     │   治理闭环面板  │
│              │                                     │   (复核+处置)   │
│              │                                     │                │
├──────────────┴─────────────────────────────────────┴────────────────┤
│  BOTTOM: Agent 工作流轨道 (10站) + 当前Agent信息 + 事件跑马灯         │
└─────────────────────────────────────────────────────────────────────┘
```

### 布局尺寸规划（1920×1080 基准）

| 区域 | 位置 | 尺寸 | 内容 |
|------|------|------|------|
| **顶栏** | 顶部固定 | 1920×56px | 品牌 + 风险等级徽章 + 综合危害性大数字 + 系统时间 + 在线状态 |
| **左上** | 左列上半 | 340×420px | 四维检测仪表板（4 引擎竖卡 + L1-L4 链路 + 进度条） |
| **中央** | 正中 | ~1200×620px | 风险态势核心球体 + 四维辐射弧 + 浮动标签 + 粒子背景 |
| **右上** | 右列上半 | 340×420px | 多平台数据流（7 平台弧形节点 + 数据量 + 粒子线） |
| **左下** | 左列下半 | 340×480px | 传播图谱（ECharts 力导向 + 传播路径时间线） |
| **右下** | 右列下半 | 340×480px | 知识图谱（ECharts 力导向）+ 治理闭环面板（复核队列 + 处置记录） |
| **底栏** | 底部固定 | 1920×64px | Agent 工作流轨道（10 站点）+ 当前 Agent 信息 + 事件跑马灯 |

### 视觉层次

```
z-index 层次（从底到顶）：
0 - 粒子背景 Canvas（全屏，position:fixed，pointer-events:none）
1 - 中央风险球体 Canvas
2 - ECharts 图表容器（传播图谱、知识图谱）
3 - HUD 浮层卡片（毛玻璃面板、顶栏、底栏）
4 - Agent 轨道动画层
5 - Tooltip / Modal / Toast
```

---

## 六、接口深度融合映射表（核心证据）

每个可视化元素 ↔ 现有接口 ↔ 刷新机制。**不新增后端**。

### 6.1 静态数据（页面加载时获取一次）

| 可视化元素 | 数据来源接口 | 字段路径 |
|---|---|---|
| 7 平台节点（名称/颜色/图标） | 前端常量 `PLATFORMS[]`（risk_detection.js:18） | `id, name, icon, color` |
| 四引擎色板 | 前端常量 + CSS | 橙/红/紫/绿 |
| Agent 轨道站点名 | 前端常量 `AGENT_STEPS` + `GOVERNANCE_STEPS` 的 `agent` 字段 | 10 个 agent 名 |
| 治理闭环 8 阶段 | `governance.closed_loop.stages[]` | 固定 8 阶段名称 |

### 6.2 触发式数据（用户提交检测时获取）

| 可视化元素 | 数据来源接口 | 字段路径 | 刷新机制 |
|---|---|---|---|
| 风险核心球体 | `POST /demo-analyze` | `results[].overall_harmfulness` | 检测完成后更新 |
| 球体颜色 | 同上 | `results[].verdict`（极高风险/高风险/中风险/低风险） | 同上 |
| 四维辐射弧 | 同上 | `results[].fusion_detail.engine_scores.{engine}.confidence` | 同上 |
| 风险标签浮动 | 同上 | `results[].risk_tags[]` | 同上 |
| 四引擎卡片置信度 | 同上 | `results[].{engine}_confidence` | 同上 |
| L1-L4 链路状态 | 同上 | `results[].workflow_trace[1].engines.{engine}`（triggered 布尔） | 同上 |
| 决策信息 | 同上 | `decision.risk_level_cn, .rule_matched, .suggestions[]` | 同上 |
| 顶栏风险等级徽章 | 同上 | `decision.risk_level_cn + decision.risk_color` | 同上 |
| 顶栏综合危害性 | 同上 | `results[].overall_harmfulness`（大数字显示） | 同上 |

### 6.3 流式数据（SSE 实时推送）

| 可视化元素 | 数据来源接口 | SSE 事件类型 | 字段路径 | 刷新机制 |
|---|---|---|---|---|
| Agent 轨道进度 | `POST /event-report/stream` | `agent_step`（round 0-5） | `data.agent, .round, .stage, .message` | SSE 实时 |
| Agent 轨道进度 | `POST /governance-package/stream` | `agent_step`（round 6-10） | 同上 | SSE 实时 |
| 事件时间线 | `event-report/stream` | `report` | `data.timeline[]` | 报告完成时 |
| 人物报告 | 同上 | `report` | `data.people[]` | 报告完成时 |
| 演变阶段 | 同上 | `report` | `data.evolution[]` | 报告完成时 |
| 传播图谱 | `governance-package/stream` | `governance` | `data.propagation_graph.nodes/edges/categories` | 治理包完成时 |
| 传播路径 | 同上 | `governance` | `data.propagation_path[]` | 同上 |
| 协同检测 | 同上 | `governance` | `data.coordination_detection.signals/.suspected_clusters` | 同上 |
| 知识图谱 | 同上 | `governance` | `data.knowledge_graph.entities/.relations` | 同上 |
| 复核队列 | 同上 | `governance` | `data.review_queue[]` | 同上 |
| 处置记录 | 同上 | `governance` | `data.disposal_records[]` | 同上 |
| 治理闭环进度 | 同上 | `governance` | `data.closed_loop.stages[]` | 同上 |

### 6.4 轮询数据（定时获取）

| 可视化元素 | 数据来源接口 | 字段路径 | 刷新机制 |
|---|---|---|---|
| 7 平台数据量 | `GET /data-counts` | `data.{weibo,douyin,...}`（7 个整数） | 每 30s 轮询 |
| 平台 Cookie 状态 | `GET /platforms` | 每平台 `cookie_active` 布尔 | 页面加载 + 爬取后 |
| 爬取进度 | `GET /crawl/status` | `data.status, .completed_platforms, .total_notes, .total_comments` | 爬取时每 2s |

### 6.5 用户交互数据（操作触发）

| 可视化元素 | 数据来源接口 | 参数 | 效果 |
|---|---|---|---|
| 复核状态更新 | `POST /review/update` | `id, status, operator, note` | 复核卡片状态变色 |
| 处置状态更新 | `POST /disposal/update` | `id, status, operator, note` | 处置卡片状态变色 |
| 报告导出 | `POST /export-report` | `format(docx/pdf)`, text, topic, detection, event_report, governance_package | 生成文件 |
| 文件下载 | `GET /download/<filename>` | filename | 触发浏览器下载 |

---

## 七、技术选型

| 层 | 选型 | 理由 |
|---|---|---|
| 图表核心 | **ECharts 5.5.1**（已在用） | 传播图谱、知识图谱、统计图均已有 ECharts 配置，零迁移 |
| 风险球体/粒子 | **Canvas 2D API**（原生） | 粒子系统已在用（risk_detection.js:1210），球体和辐射弧用 Canvas 绘制性能最优 |
| Agent 轨道动画 | **CSS Animation + JS 计时器** | 流水线动画用 CSS 过渡 + 状态驱动的 class 切换，轻量高效 |
| SSE 客户端 | **Fetch + ReadableStream**（已在用） | 现有 SSE 解析逻辑（`startEventReport`/`startGovernancePackage`）可直接复用 |
| 布局框架 | **CSS Grid + Flexbox**（原生） | 指挥中心布局用 Grid 指定区域，已有 `panel-grid` 等模式 |
| 字体 | **Rajdhani + JetBrains Mono**（已在用） | 品牌一致性 |
| 框架 | **原生 JS**（不引入 React/Vue） | 匹配现有 Flask 模板 SPA，零迁移成本 |

**性能基准**：
- ECharts 力导向图在 200-500 节点范围内 60fps 流畅（传播图谱通常 10-20 节点，知识图谱 10-30 实体，**远在舒适区**）
- Canvas 2D 粒子系统：现有 55 粒子 + 连线，CPU 占用 < 1%
- SSE 流式解析：现有逻辑已验证稳定

---

## 八、核心场景详细设计

### 场景 A：单条样本快速检测（比赛演示核心路径）

用户操作流程与大屏响应：

```
1. 用户在顶栏或输入面板粘贴文本
   → 大屏显示"等待检测"空态（球体灰色微光，轨道全灰）

2. 点击"开始检测" → POST /demo-analyze
   → 四引擎卡片同时启动 L1-L4 链路扫描动画
   → 风险核心球体开始"预热"脉冲
   → Agent 轨道第 0 站（RiskDetection）点亮

3. 检测完成（< 1s）
   → 风险核心球体变色（按 verdict）+ 四维辐射弧展开
   → 四引擎卡片显示最终分数 + L1-L4 全绿
   → 顶栏风险等级徽章更新 + 综合危害性数字刷新
   → Agent 轨道第 0 站完成标记

4. 自动触发事件研判 → POST /event-report/stream
   → Agent 轨道 1-5 站逐个点亮，当前站脉冲
   → 底栏显示当前 Agent 的 stage + message
   → 每站完成时，对应面板逐步填充：
     · 站 1(DataSource)：左上四引擎卡片更新数据来源标注
     · 站 2(Timeline)：中央球体下方出现事件时间线摘要
     · 站 3(PeopleProfiler)：中央球体周围出现人物标记
     · 站 4(RiskSynthesis)：风险核心综合研判更新
     · 站 5(ReportWriter)：顶栏出现"报告就绪"提示

5. 自动触发治理增强 → POST /governance-package/stream
   → Agent 轨道 6-10 站逐个点亮
   → 每站完成时，对应面板逐步填充：
     · 站 6(PlatformCollector)：右上平台节点更新数据量
     · 站 7(PropagationGraph)：左下传播图谱渲染节点+边
     · 站 8(CoordinationDetector)：右下协同检测信号面板更新
     · 站 9(KnowledgeGraph)：右下知识图谱渲染实体+关系
     · 站 10(HumanReview)：右下复核队列+处置记录面板渲染

6. 全部完成
   → 治理闭环进度条全绿
   → 导出按钮可用
   → 大屏进入"稳态"展示
```

### 场景 B：批量分析任务监控

```
1. 用户输入关键词 → POST /init + /analyze
   → Agent 轨道第 0 站持续脉冲
   → 四引擎卡片持续更新（每检测一条更新分数）

2. 轮询 /status → 任务进行中
   → 顶栏显示"已检测 N/M 条"
   → 四引擎卡片的置信度为当前最新值

3. 任务完成 → GET /result/<id> + /stats/<id>
   → 大屏一次性刷新所有面板为最终结果
   → 风险统计柱状图更新（高/中/低分布）
```

### 场景 C：数据采集监控

```
1. 用户输入关键词 + 选择平台 → POST /crawl
   → 右上平台节点开始逐个脉冲
   → 粒子从当前平台流向风险核心

2. 轮询 /crawl/status（每 2s）
   → 当前平台节点高亮 + 脉冲
   → 已完成平台节点变绿
   → 采集统计数字实时更新
   → 采集日志以跑马灯形式滚动

3. 采集完成
   → 所有平台节点进入稳态
   → 数据量数字固定
   → 提示可进行风险检测
```

---

## 九、文件清单

### 新建

1. **`RiskDetectionEngine/templates/dashboard.html`** — 大屏页面，独立于现有 `risk_detection.html`
   - 顶栏：品牌 + 风险徽章 + 危害性数字 + 时钟 + 状态
   - 中央 Canvas：风险核心球体
   - 左列：四维检测仪表板 + 传播图谱
   - 右列：多平台数据流 + 知识图谱 + 治理闭环
   - 底栏：Agent 工作流轨道
   - 模态弹窗：引擎详情、人物报告、复核操作

2. **`RiskDetectionEngine/static/js/dashboard.js`** — 大屏核心 JS（ES Module）
   - `DashboardCore` 模块：状态管理 + 数据适配 + 可视化编排
   - `RiskCore` 模块：Canvas 风险球体渲染（球体 + 辐射弧 + 粒子）
   - `DetectionPanel` 模块：四引擎卡片 + L1-L4 链路
   - `PlatformFlow` 模块：7 平台节点 + 数据流动画
   - `AgentPipeline` 模块：10 站轨道 + SSE 监听
   - `GovernancePanel` 模块：复核队列 + 处置记录 + 闭环进度

3. **`RiskDetectionEngine/static/css/dashboard.css`** — 大屏专用样式
   - 1920×1080 指挥中心 Grid 布局
   - HUD 浮层卡片（毛玻璃）
   - Agent 轨道动画
   - 响应式降级（≤1680px 收起侧面板，≤1280px 退化为现有 5-Tab 布局）

4. **`RiskDetectionEngine/static/js/dashboard-charts.js`** — ECharts 图表封装
   - `renderPropagationGraph()`：复用现有配置，升级大屏配色
   - `renderKnowledgeGraph()`：复用现有配置，升级大屏配色
   - `renderRiskStats()`：风险统计柱状图
   - `renderPlatformDist()`：平台分布饼图

### 修改（仅路由注册）

5. **`RiskDetectionEngine/flask_interface.py`** — 新增 1 个路由：
   ```python
   @risk_bp.route('/dashboard')
   def dashboard_page():
       """大屏态势感知页面"""
   ```
   其他接口**零改动**。

### 不改动

- 现有 `risk_detection.html/js/css` 完全保留
- 现有 24 个 API 端点**零改动**
- 后端 Agent/Engine/DB **零改动**

---

## 十、关键数据结构映射（前端实现参考）

### 10.1 风险核心球体映射

```javascript
// POST /api/risk/demo-analyze → response.data.results[0]
const coreData = {
  harm:     result.overall_harmfulness,        // 0-1 → 球体半径 + 脉冲频率
  verdict:  result.verdict,                    // "极高风险"等 → 球体颜色
  tags:     result.risk_tags,                  // ["谣言","网络暴力"] → 浮动标签
  engines: {
    rumor:     result.fusion_detail.engine_scores.rumor.confidence,     // 0-1 → 上弧长
    cyber:     result.fusion_detail.engine_scores.cyberbullying.confidence, // → 右弧长
    improper:  result.fusion_detail.engine_scores.improper_speech.confidence, // → 下弧长
    privacy:   result.fusion_detail.engine_scores.privacy_leak.confidence,   // → 左弧长
  },
  triggered: result.workflow_trace[1].engines, // {rumor:true, cyberbullying:false, ...}
};
```

### 10.2 Agent 轨道映射

```javascript
// SSE event: type="agent_step"
const step = {
  agent:  payload.data.agent,    // "RiskDetectionAgent" 等
  round:  payload.data.round,    // 0-10
  stage:  payload.data.stage,    // "四维风险检测" 等
  message: payload.data.message, // 详细描述
};
// round → 轨道第 N 站点亮
// stage → 站点下方标签文字
// message → 底栏跑马灯内容
```

### 10.3 传播图谱映射

```javascript
// SSE event: type="governance" → payload.data.propagation_graph
const graph = {
  nodes:      governance.propagation_graph.nodes,      // 直接传给 ECharts series.data
  edges:      governance.propagation_graph.edges,      // 直接传给 ECharts series.links
  categories: governance.propagation_graph.categories,  // 直接传给 ECharts series.categories
  path:       governance.propagation_path,             // 4阶段时间线
};
// ECharts 配置复用现有 renderPropagationGraph()，修改 tooltip backgroundColor 为大屏风格
```

### 10.4 四引擎链路映射

```javascript
// POST /api/risk/demo-analyze → response.data.results[0]
const engines = [
  {
    name: '谣言', color: '#FF9100', key: 'rumor',
    confidence: result.rumor_confidence,
    triggered: result.workflow_trace[1].engines.rumor,
    detail: result.rumor_detail,  // {lv1:{skip,initial_score,risk_signals}, lv2:{...}, lv3:{...}, lv4:{...}}
  },
  {
    name: '网暴', color: '#FF5252', key: 'cyberbullying',
    confidence: result.cyberbullying_confidence,
    triggered: result.workflow_trace[1].engines.cyberbullying,
    detail: result.cyberbullying_detail,
  },
  {
    name: '不当言论', color: '#B388FF', key: 'improper',
    confidence: result.improper_confidence,
    triggered: result.workflow_trace[1].engines.improper_speech,
    detail: result.improper_detail,
  },
  {
    name: '隐私泄露', color: '#00E676', key: 'privacy',
    confidence: result.privacy_leak_confidence,
    triggered: result.workflow_trace[1].engines.privacy_leak,
    detail: result.privacy_leak_detail,
  },
];
// confidence → 进度条填充比例
// triggered → L1 指示器是否高亮
// detail.lv1.skip → 是否跳过后续级（未触发时全灰）
```

---

## 十一、分期实施路线

| 期 | 交付 | 价值 | 依赖接口 |
|---|---|---|---|
| **P0 地基** | dashboard.html 骨架 + Grid 布局 + CSS 变量继承 + Flask 路由 + 空态展示 | 后续区域的承重墙 | `/page`（仅路由） |
| **P1 核心** | 风险态势核心球体（Canvas）+ 四维辐射弧 + 顶栏 KPI + SSE 数据适配 | 大屏中心"看得见风险" | `/demo-analyze`、`/event-report/stream` |
| **P2 检测+平台** | 四维检测仪表板（4 引擎卡+链路）+ 多平台数据流（7 节点） | "看得见检测过程和平台态势" | `/demo-analyze`、`/data-counts`、`/platforms`、`/crawl/status` |
| **P3 轨道** | Agent 工作流轨道（10 站）+ SSE 实时推进 + 底栏信息 | "看得见 Agent 协作过程" | `/event-report/stream`、`/governance-package/stream` |
| **P4 图谱+治理** | 传播图谱 + 知识图谱 + 治理闭环面板 + 复核/处置交互 + 导出 | 完整治理闭环可视化 | `/governance-package/stream`、`/review/update`、`/disposal/update`、`/export-report` |
| **P5 打磨** | 响应式降级 + 性能优化 + 空态/错误态 + 微动效 + 比赛演示优化 | 大屏级体验打磨 | 无新依赖 |

**建议 MVP = P0 + P1 + P2**：先让核心风险可视化和四引擎面板亮起来，比赛演示最核心的价值点。后续 P3-P5 逐期叠加。

---

## 十二、性能与稳健性保障

1. **增量更新**：SSE 事件只更新变化的面板，不全量重绘。
2. **Canvas 按需渲染**：风险球体使用 `requestAnimationFrame`，仅在数据变化时重绘球体属性，不重建 Canvas。
3. **ECharts 复用**：图表实例创建一次，后续用 `setOption()` 增量更新，不销毁重建。
4. **优雅降级**：接口失败时对应面板显示骨架 + Toast 提示，不阻塞其他面板。
5. **响应式**：大屏（≥1920）全展开；中屏（1280-1920）收起右侧栏为可展开抽屉；小屏（<1280）退化为现有 5-Tab 布局（直接跳转 `/page`）。
6. **内存管控**：SSE 连接在检测完成后自动关闭；轮询在页面不可见时暂停（`document.visibilitychange`）。
7. **脱敏继承**：后端接口已做兜底脱敏，大屏无需额外处理。

---

## 十三、与现有系统的关系

```
┌────────────────────────────────────────────────────────┐
│                    用户入口                              │
│  /api/risk/page        →  5-Tab 操作界面（现有，保留）    │
│  /api/risk/dashboard   →  大屏态势界面（新增）           │
├────────────────────────────────────────────────────────┤
│                    后端 API                              │
│  24 个端点完全共享，两个界面调用同一套接口                  │
│  大屏是纯前端新增，后端零改动                              │
├────────────────────────────────────────────────────────┤
│                    操作流程                              │
│  操作界面：用于配置、上传、深度操作                        │
│  大屏界面：用于态势展示、实时监控、比赛演示                 │
│  两者可同时打开（同一浏览器不同 Tab 页）                   │
└────────────────────────────────────────────────────────┘
```

---

## 十四、关键决策点

1. **独立页面 vs 新增 Tab**：推荐**独立页面**（`/dashboard`），因为大屏是全屏沉浸式布局，与 5-Tab 操作界面逻辑不同，独立更灵活。
2. **Canvas 球体 vs CSS/SVG**：推荐 **Canvas 2D**，因为需要粒子动画和动态渐变，Canvas 性能最优且与现有粒子系统一致。
3. **3D 升级预留**：当前用 ECharts 2D 力导向图 + Canvas 2D 球体。若后续需要 3D，可在 `dashboard.js` 中替换为 `3d-force-graph`（three.js 封装），数据结构不变。
4. **MVP 场景**：推荐**风险核心球体 + 四维检测面板**（P1+P2），这是比赛演示最有冲击力的部分。
5. **比赛 vs 生产**：大屏优先服务比赛演示场景（单条样本快速检测），批量分析为增强功能。

---

确认方向后，将进入详细实施计划（P0/P1 的文件清单、组件设计、构建顺序）。
