# 智舆哨兵 风险态势大屏 MVP 实施计划

> 基于全景设计文档（`docs/risk-sentinel-dashboard-design.md`），聚焦 P0+P1+P2 三期交付。
> 核心交付：独立大屏页面 + 风险态势核心球体 + 四维检测仪表板 + 多平台数据流 + 顶栏 KPI。

---

## Context（为什么做）

用户要做一个**面向比赛演示的风险态势感知大屏**，在现有 RiskDetectionEngine 24 个 API 端点基础上，新增一个独立的全屏指挥中心式可视化界面。已完成全景设计（见 `docs/risk-sentinel-dashboard-design.md`）并确认方向：

- **独立页面**：`/api/risk/dashboard`，不影响现有 5-Tab 操作界面。
- **MVP 核心**：风险态势核心球体（Canvas）+ 四维检测仪表板（4 引擎卡片）+ 多平台数据流（7 节点）+ 顶栏 KPI + Agent 轨道骨架。
- **原生 JS**（不引入 React/Vue），ECharts 5.5.1（已在用）。
- **API 取数**：复用现有 `api()` 封装（risk_detection.js:58），大屏 JS 中重写轻量版。
- **后端零改动**：仅新增 1 个路由返回大屏 HTML。

预期产出：用户打开 `/api/risk/dashboard`，看到一个全屏指挥中心视图。粘贴舆情文本点击检测后，风险核心球体变色展开、四引擎面板实时更新、Agent 轨道逐站点亮。**复用全部现有接口、仅 1 行后端改动**。

---

## 已核实的源码事实（实施依据，已对照真实源码）

### API 方法与响应路径（已确认存在）

- `POST /api/risk/demo-analyze`（flask_interface.py:255）：返回 `{code, data: {task, results, decision}}`。`results[0].overall_harmfulness` 为 float 0-1，`results[0].verdict` 为 "极高风险"|"高风险"|"中风险"|"低风险"。
- `POST /api/risk/event-report/stream`（flask_interface.py:302）：SSE 流。事件类型 `agent_step`(round 0-5)、`detection`、`report`、`done`、`error`。SSE 格式 `data: <json>\n\n`。
- `POST /api/risk/governance-package/stream`（flask_interface.py:381）：SSE 流。事件类型 `agent_step`(round 6-10)、`governance`、`done`、`error`。
- `GET /api/risk/data-counts`（flask_interface.py:903）：返回 `{code, data: {weibo:0, douyin:0, ...}}`。数据库不可用时返回演示统计。
- `GET /api/risk/platforms`（flask_interface.py）：返回平台列表 + `cookie_active` 状态。
- `GET /api/risk/crawl/status`（flask_interface.py:898）：返回爬取进度。
- `POST /api/risk/export-report`（flask_interface.py）：参数 `format`, `text`, `topic`, `detection`, `event_report`, `governance_package`。
- `GET /api/risk/download/<filename>`：下载导出文件。

### ⚠️ 封装要点（最易踩坑）

- 现有 `api()` 函数（risk_detection.js:58）：路径前缀为 `/api/risk`，读 `resp.text()` 后 `JSON.parse`，失败时包装为 `{code, message}`。大屏需重写轻量版，逻辑相同。
- SSE 解析：现有 `startEventReport()`（risk_detection.js:183）使用 `resp.body.getReader()` + `TextDecoder('utf-8')`，按 `\n\n` 切分，取 `data:` 前缀行 JSON 解析。大屏复用此模式。
- 所有检测结果的置信度字段均为 float，保留 4 位小数（0.xxxx），范围 0-1。
- `workflow_trace[1].engines` 是 dict，键名为 `rumor`, `cyberbullying`, `improper_speech`, `privacy_leak`（注意 `improper_speech` 有下划线，不是 `improper`）。
- `fusion_detail.engine_scores` 的键名与上面相同。

### 现有前端结构（已确认）

- `templates/risk_detection.html`（547 行）：5-Tab SPA，ECharts 5.5.1 CDN，Google Fonts。
- `static/js/risk_detection.js`（1479 行）：`PLATFORMS` 数组 7 平台，`api()` 封装，SSE 解析，ECharts 图表初始化。
- `static/css/risk_detection.css`（1066 行）：CSS 变量体系，深色 HUD 主题。
- `flask_interface.py`：Blueprint `risk_bp` 前缀 `/api/risk`。`risk_page()` 返回 `templates/risk_detection.html`，`risk_static()` 服务 static/ 目录。

---

## 文件清单

### 新建

1. **`RiskDetectionEngine/templates/dashboard.html`** — 大屏页面
   - 全屏 Grid 布局（7 区域）
   - 中央 Canvas 容器
   - 左列（四维检测 + 传播图谱）和右列（平台流 + 知识图谱 + 治理）面板
   - 顶栏 + 底栏 HUD
   - 输入区域（textarea + 检测按钮）
   - 模态弹窗（引擎详情、复核操作）

2. **`RiskDetectionEngine/static/js/dashboard.js`** — 大屏核心 JS
   - `DashboardState`：全局状态对象
   - `dashApi()`：轻量 API 封装（复用现有逻辑）
   - `SSEClient`：SSE 流式连接封装
   - `RiskCoreRenderer`：Canvas 风险球体渲染器
   - `DetectionPanel`：四引擎面板控制器
   - `PlatformFlowRenderer`：7 平台节点渲染器
   - `AgentPipeline`：10 站轨道控制器
   - `ChartManager`：ECharts 图表管理
   - `GovernancePanel`：治理闭环面板
   - `initDashboard()`：初始化入口

3. **`RiskDetectionEngine/static/css/dashboard.css`** — 大屏样式
   - 全局 Grid 布局
   - HUD 面板（毛玻璃）
   - Canvas 容器
   - Agent 轨道
   - 输入面板
   - 响应式

### 修改（仅 1 处路由注册）

4. **`RiskDetectionEngine/flask_interface.py`** — 在现有路由区域新增：
   ```python
   @risk_bp.route('/dashboard')
   def dashboard_page():
       """风险态势感知大屏"""
       # 复用现有 Jinja 环境加载 dashboard.html
       template = JINJA_ENV.get_template('dashboard.html')
       return template.render()
   ```
   其他**零改动**。

---

## dashboard.html 页面结构

```html
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>智舆哨兵 · 风险态势感知大屏</title>
    <link href="https://fonts.googleapis.com/css2?family=Rajdhani:wght@400;500;600;700&family=JetBrains+Mono:wght@300;400;500&display=swap" rel="stylesheet">
    <script src="https://cdn.jsdelivr.net/npm/echarts@5.5.1/dist/echarts.min.js"></script>
    <link rel="stylesheet" href="/api/risk/static/css/dashboard.css">
</head>
<body>
    <!-- z-0: 粒子背景 -->
    <canvas id="particle-canvas"></canvas>

    <!-- z-3: 顶栏 HUD -->
    <header class="hud-top">
        <div class="hud-brand">
            <span class="brand-title">RISK SENTINEL</span>
            <span class="brand-sub">智舆哨兵 · 风险态势感知</span>
        </div>
        <div class="hud-kpi">
            <div class="kpi-item">
                <span class="kpi-label">风险等级</span>
                <span class="kpi-value risk-badge" id="kpi-level">待检测</span>
            </div>
            <div class="kpi-item">
                <span class="kpi-label">综合危害性</span>
                <span class="kpi-value mono" id="kpi-harm">--</span>
            </div>
            <div class="kpi-item">
                <span class="kpi-label">风险标签</span>
                <span class="kpi-value" id="kpi-tags">--</span>
            </div>
            <div class="kpi-item">
                <span class="kpi-label">检测条数</span>
                <span class="kpi-value mono" id="kpi-count">0</span>
            </div>
        </div>
        <div class="hud-meta">
            <span class="system-clock" id="system-clock">--:--:--</span>
            <span class="status-dot"></span>
            <span class="status-text">ONLINE</span>
        </div>
    </header>

    <!-- 主内容 Grid：左 | 中央 | 右 -->
    <main class="dashboard-grid">

        <!-- 左列 -->
        <aside class="dash-left">
            <!-- 输入面板 -->
            <div class="hud-card dash-input-panel">
                <div class="card-header">
                    <span class="card-badge">INPUT</span>
                    <span class="card-title">舆情样本输入</span>
                </div>
                <textarea id="dash-text-input" rows="3" placeholder="粘贴舆情文本进行快速风险检测..."></textarea>
                <div class="input-actions">
                    <button class="btn-primary" id="btn-dash-detect">运行检测</button>
                    <button class="btn-secondary" id="btn-dash-full">完整分析</button>
                </div>
            </div>

            <!-- 四维检测仪表板 -->
            <div class="hud-card dash-detection-panel">
                <div class="card-header">
                    <span class="card-badge">DETECTION</span>
                    <span class="card-title">四维风险检测</span>
                </div>
                <div class="engine-cards" id="dash-engines">
                    <!-- 4 张引擎卡片由 JS 动态生成 -->
                </div>
            </div>

            <!-- 传播图谱 -->
            <div class="hud-card dash-propagation-panel">
                <div class="card-header">
                    <span class="card-badge">PROPAGATION</span>
                    <span class="card-title">传播图谱</span>
                </div>
                <div class="chart-container" id="dash-chart-propagation"></div>
                <div class="propagation-timeline" id="dash-prop-path"></div>
            </div>
        </aside>

        <!-- 中央 -->
        <section class="dash-center">
            <div id="risk-core-container">
                <canvas id="risk-core-canvas"></canvas>
                <div class="core-tags" id="core-tags"></div>
            </div>
            <div class="core-empty" id="core-empty">
                <div class="empty-icon">◈</div>
                <div class="empty-text">等待舆情样本输入</div>
                <div class="empty-hint">在左侧面板粘贴文本，点击"运行检测"</div>
            </div>
        </section>

        <!-- 右列 -->
        <aside class="dash-right">
            <!-- 多平台数据流 -->
            <div class="hud-card dash-platform-panel">
                <div class="card-header">
                    <span class="card-badge">PLATFORMS</span>
                    <span class="card-title">多平台数据流</span>
                </div>
                <div class="platform-flow" id="dash-platforms">
                    <!-- 7 平台节点由 JS 动态生成 -->
                </div>
            </div>

            <!-- 知识图谱 -->
            <div class="hud-card dash-knowledge-panel">
                <div class="card-header">
                    <span class="card-badge">KNOWLEDGE</span>
                    <span class="card-title">知识图谱</span>
                </div>
                <div class="chart-container" id="dash-chart-knowledge"></div>
            </div>

            <!-- 治理闭环 -->
            <div class="hud-card dash-governance-panel">
                <div class="card-header">
                    <span class="card-badge">GOVERNANCE</span>
                    <span class="card-title">治理闭环</span>
                </div>
                <div class="closed-loop-bar" id="dash-closed-loop">
                    <!-- 8 阶段进度条由 JS 动态生成 -->
                </div>
                <div class="review-queue" id="dash-review-queue"></div>
                <div class="disposal-list" id="dash-disposal-list"></div>
                <div class="export-actions">
                    <button class="btn-primary" id="btn-dash-export-docx">导出 Word</button>
                    <button class="btn-secondary" id="btn-dash-export-pdf">导出 PDF</button>
                </div>
            </div>
        </aside>
    </main>

    <!-- z-4: 底栏 HUD -->
    <footer class="hud-bottom">
        <div class="agent-pipeline" id="agent-pipeline">
            <!-- 10 站轨道由 JS 动态生成 -->
        </div>
        <div class="agent-info" id="agent-info">
            <span class="agent-current" id="agent-current-label">系统就绪</span>
            <span class="agent-message" id="agent-message"></span>
        </div>
    </footer>

    <!-- Toast -->
    <div class="toast-container" id="toast-container"></div>

    <script src="/api/risk/static/js/dashboard.js"></script>
</body>
</html>
```

---

## dashboard.js 组件设计

```
// === 全局状态 ===
const DS = {
  visible: false,
  detecting: false,
  currentText: '',
  detection: null,        // demo-analyze 结果
  eventReport: null,      // event-report 结果
  governance: null,       // governance-package 结果
  charts: {},             // ECharts 实例
  coreRenderer: null,     // RiskCoreRenderer 实例
  rafId: null,
};

// === 常量 ===
const PLATFORMS = [
  { id:'weibo',       name:'微博',   icon:'微', color:'#FF5252' },
  { id:'douyin',      name:'抖音',   icon:'抖', color:'#00E5FF' },
  { id:'bilibili',    name:'B站',    icon:'B',  color:'#B388FF' },
  { id:'xiaohongshu', name:'小红书', icon:'书', color:'#FF9100' },
  { id:'kuaishou',    name:'快手',   icon:'快', color:'#FFD600' },
  { id:'zhihu',       name:'知乎',   icon:'知', color:'#00E676' },
  { id:'tieba',       name:'贴吧',   icon:'贴', color:'#607080' },
];

const ENGINES = [
  { name:'谣言',     color:'#FF9100', key:'rumor',           icon:'⚠' },
  { name:'网暴',     color:'#FF5252', key:'cyberbullying',   icon:'⚔' },
  { name:'不当言论', color:'#B388FF', key:'improper_speech', icon:'✕' },
  { name:'隐私泄露', color:'#00E676', key:'privacy_leak',    icon:'🔓' },
];

const AGENT_STEPS = [
  { agent:'RiskDetectionAgent',      round:0,  stage:'四维风险检测' },
  { agent:'DataSourceAgent',         round:1,  stage:'数据归集' },
  { agent:'TimelineAgent',           round:2,  stage:'演变分析' },
  { agent:'PeopleProfilerAgent',     round:3,  stage:'人物分析' },
  { agent:'RiskSynthesisAgent',      round:4,  stage:'综合研判' },
  { agent:'ReportWriterAgent',       round:5,  stage:'报告生成' },
  { agent:'PlatformCollectorAgent',  round:6,  stage:'多平台归集' },
  { agent:'PropagationGraphAgent',   round:7,  stage:'传播图谱' },
  { agent:'CoordinationDetectorAgent', round:8, stage:'协同检测' },
  { agent:'KnowledgeGraphAgent',     round:9,  stage:'知识图谱' },
  { agent:'HumanReviewAgent',        round:10, stage:'人工复核' },
];

const CLOSED_LOOP_STAGES = ['采集数据','风险检测','传播图谱','协同识别','知识图谱','人工复核','处置闭环','报告导出'];

// === API 封装 ===
async function dashApi(path, opts = {}) {
  const resp = await fetch(`/api/risk${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...opts
  });
  const text = await resp.text();
  try { return text ? JSON.parse(text) : {}; }
  catch(_) { return { code: resp.status, message: text }; }
}

// === SSE 封装 ===
async function* readSSE(url, body) {
  const resp = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  const reader = resp.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buffer = '';
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const blocks = buffer.split('\n\n');
    buffer = blocks.pop();
    for (const block of blocks) {
      if (!block.trim()) continue;
      for (const line of block.split('\n')) {
        if (line.startsWith('data:')) {
          try { yield JSON.parse(line.slice(5).trim()); }
          catch(_) {}
        }
      }
    }
  }
  if (buffer.trim()) {
    for (const line of buffer.split('\n')) {
      if (line.startsWith('data:')) {
        try { yield JSON.parse(line.slice(5).trim()); }
        catch(_) {}
      }
    }
  }
}

// === RiskCoreRenderer ===
class RiskCoreRenderer {
  constructor(canvas) { /* 初始化 Canvas 2D, 球体状态 */ }
  update(data) {
    // data = { harm, verdict, engines:{rumor,cyber,improper,privacy}, tags[], triggered:{} }
    // 映射到球体半径、颜色、四弧长度、脉冲频率
  }
  render() {
    // 每帧绘制：清空 → 背景辉光 → 球体 → 四维弧 → 标签
  }
  startAnimation() { /* requestAnimationFrame 循环 */ }
  stopAnimation() { /* cancelAnimationFrame */ }
  renderEmpty() { /* 灰色微光空态 */ }
}

// === DetectionPanel ===
class DetectionPanel {
  constructor(container) { /* 渲染 4 引擎卡片骨架 */ }
  updateEngines(result) {
    // result = demo-analyze results[0]
    // 更新每张卡片的：置信度数字、进度条、L1-L4 链路状态、violation_segments
  }
  reset() { /* 全部归零 */ }
}

// === PlatformFlowRenderer ===
class PlatformFlowRenderer {
  constructor(container) { /* 渲染 7 平台节点 */ }
  updateCounts(data) {
    // data = /data-counts 响应
    // 更新节点大小、数据量数字
  }
  updateCrawlStatus(status) {
    // 当前平台高亮脉冲
  }
}

// === AgentPipeline ===
class AgentPipeline {
  constructor(container) { /* 渲染 10 站轨道 */ }
  activateStep(round) {
    // round 站脉冲 + 之前站完成标记 + message 更新
  }
  completeAll() { /* 全部完成 */ }
  reset() { /* 全部灰 */ }
}

// === 主流程 ===
async function runQuickDetect(text) {
  DS.detecting = true;
  pipeline.reset();
  pipeline.activateStep(0); // RiskDetectionAgent

  // 1. 快速检测
  const res = await dashApi('/demo-analyze', { text });
  if (res.code !== 200) { toast(res.message, 'error'); return; }

  const result = res.data.results[0];
  DS.detection = res.data;

  // 2. 更新所有面板
  riskCore.update({
    harm: result.overall_harmfulness,
    verdict: result.verdict,
    engines: {
      rumor: result.fusion_detail.engine_scores.rumor.confidence,
      cyber: result.fusion_detail.engine_scores.cyberbullying.confidence,
      improper: result.fusion_detail.engine_scores.improper_speech.confidence,
      privacy: result.fusion_detail.engine_scores.privacy_leak.confidence,
    },
    tags: result.risk_tags,
    triggered: result.workflow_trace[1].engines,
  });
  detectionPanel.updateEngines(result);
  updateTopBar(res.data);
  pipeline.activateStep(0); // 标记完成

  DS.detecting = false;
}

async function runFullAnalysis(text, topic) {
  await runQuickDetect(text);

  // 3. 事件研判流
  for await (const event of readSSE('/api/risk/event-report/stream', { text, topic })) {
    if (event.type === 'agent_step') {
      pipeline.activateStep(event.data.round);
      updateAgentInfo(event.data);
    } else if (event.type === 'report') {
      DS.eventReport = event.data;
      renderEventTimeline(event.data.timeline);
    }
  }

  // 4. 治理增强流
  const govBody = {
    text, topic,
    detection: DS.detection,
    event_report: DS.eventReport,
  };
  for await (const event of readSSE('/api/risk/governance-package/stream', govBody)) {
    if (event.type === 'agent_step') {
      pipeline.activateStep(event.data.round);
      updateAgentInfo(event.data);
    } else if (event.type === 'governance') {
      DS.governance = event.data;
      renderPropagationGraph(event.data.propagation_graph);
      renderKnowledgeGraph(event.data.knowledge_graph);
      renderGovernancePanel(event.data);
    }
  }

  pipeline.completeAll();
}

// === 初始化 ===
function initDashboard() {
  // Canvas 初始化
  riskCore = new RiskCoreRenderer(document.getElementById('risk-core-canvas'));
  riskCore.renderEmpty();
  riskCore.startAnimation();

  // 面板初始化
  detectionPanel = new DetectionPanel(document.getElementById('dash-engines'));
  platformFlow = new PlatformFlowRenderer(document.getElementById('dash-platforms'));
  pipeline = new AgentPipeline(document.getElementById('agent-pipeline'));
  renderClosedLoop(CLOSED_LOOP_STAGES);

  // 事件绑定
  document.getElementById('btn-dash-detect').onclick = () => {
    const text = document.getElementById('dash-text-input').value.trim();
    if (!text) { toast('请输入舆情文本', 'error'); return; }
    runQuickDetect(text);
  };
  document.getElementById('btn-dash-full').onclick = () => {
    const text = document.getElementById('dash-text-input').value.trim();
    if (!text) { toast('请输入舆情文本', 'error'); return; }
    runFullAnalysis(text, '复合型网络舆情事件');
  };

  // 时钟
  setInterval(() => {
    document.getElementById('system-clock').textContent = new Date().toLocaleTimeString('zh-CN', { hour12: false });
  }, 1000);

  // 平台数据轮询
  loadPlatformData();
  setInterval(loadPlatformData, 30000);

  // 粒子背景
  initParticles();
}

document.addEventListener('DOMContentLoaded', initDashboard);
```

---

## dashboard.css 核心布局

```css
/* === 全局 Grid 布局 === */
.dashboard-grid {
  display: grid;
  grid-template-columns: 340px 1fr 340px;
  grid-template-rows: 1fr;
  gap: 12px;
  padding: 68px 16px 80px; /* 顶栏56px + 间距12px, 底栏64px + 间距16px */
  height: 100vh;
  overflow: hidden;
}

/* === 顶栏 === */
.hud-top {
  position: fixed; top: 0; left: 0; right: 0; z-index: 3;
  height: 56px; display: flex; align-items: center;
  background: rgba(10,14,23,0.85); backdrop-filter: blur(12px);
  border-bottom: 1px solid var(--border-color);
  padding: 0 20px;
}

/* === 底栏 === */
.hud-bottom {
  position: fixed; bottom: 0; left: 0; right: 0; z-index: 3;
  height: 64px; display: flex; align-items: center;
  background: rgba(10,14,23,0.85); backdrop-filter: blur(12px);
  border-top: 1px solid var(--border-color);
  padding: 0 20px;
}

/* === 左右列 === */
.dash-left, .dash-right {
  display: flex; flex-direction: column; gap: 12px;
  overflow-y: auto; overflow-x: hidden;
}

/* === 中央 === */
.dash-center {
  position: relative;
  display: flex; align-items: center; justify-content: center;
}

/* === HUD 卡片（毛玻璃）=== */
.hud-card {
  background: rgba(17,24,39,0.7);
  backdrop-filter: blur(8px);
  border: 1px solid var(--border-color);
  border-radius: 8px;
  padding: 12px;
  position: relative;
}
.hud-card::before {
  content: '';
  position: absolute; top: 0; left: 10%; right: 10%; height: 1px;
  background: linear-gradient(90deg, transparent, rgba(0,229,255,0.3), transparent);
}

/* === 四引擎卡片 === */
.engine-cards {
  display: grid; grid-template-columns: 1fr 1fr; gap: 8px;
}
.engine-card {
  background: var(--bg-tertiary);
  border-radius: 6px; padding: 8px 10px;
  border-left: 3px solid var(--engine-color);
}
.engine-card .engine-score {
  font-family: var(--font-mono); font-size: 20px; font-weight: 700;
  color: var(--engine-color);
}
.engine-chain {
  display: flex; gap: 4px; margin-top: 6px;
}
.chain-step {
  width: 16px; height: 16px; border-radius: 50%;
  border: 1px solid var(--border-color); background: transparent;
  font-size: 8px; display: flex; align-items: center; justify-content: center;
  color: var(--text-muted);
}
.chain-step.done { background: var(--engine-color); color: #0A0E17; border-color: var(--engine-color); }
.chain-step.active { border-color: var(--engine-color); animation: pulse-dot 1.5s infinite; }

/* === Agent 轨道 === */
.agent-pipeline {
  display: flex; align-items: center; gap: 0;
  flex: 1; overflow: hidden;
}
.pipeline-station {
  display: flex; align-items: center; gap: 0;
}
.station-dot {
  width: 14px; height: 14px; border-radius: 50%;
  border: 2px solid #2a3a4a; background: transparent;
  position: relative; flex-shrink: 0;
}
.station-dot.done { background: var(--accent-green); border-color: var(--accent-green); }
.station-dot.active { border-color: var(--accent-cyan); box-shadow: 0 0 8px var(--accent-cyan); animation: pulse-dot 1.5s infinite; }
.station-line {
  width: 40px; height: 2px; background: #2a3a4a; flex-shrink: 0;
}
.station-line.done { background: var(--accent-green); }
.station-line.active { background: linear-gradient(90deg, var(--accent-green), var(--accent-cyan)); }

/* === 平台节点 === */
.platform-flow {
  display: flex; flex-wrap: wrap; gap: 8px; justify-content: center;
}
.platform-node {
  width: 56px; height: 56px; border-radius: 50%;
  background: var(--bg-tertiary); border: 2px solid var(--node-color);
  display: flex; flex-direction: column; align-items: center; justify-content: center;
  font-size: 12px; color: var(--text-primary);
  position: relative; cursor: pointer;
}
.platform-node .node-count {
  font-family: var(--font-mono); font-size: 10px;
  color: var(--text-muted); margin-top: 2px;
}
.platform-node.active { box-shadow: 0 0 12px var(--node-color); }

/* === 闭环进度条 === */
.closed-loop-bar {
  display: flex; gap: 2px; margin-bottom: 8px;
}
.loop-stage {
  flex: 1; height: 4px; background: #2a3a4a; border-radius: 2px;
  position: relative;
}
.loop-stage.done { background: var(--accent-green); }
.loop-stage.active { background: var(--accent-cyan); animation: pulse-dot 1.5s infinite; }
.loop-stage-label {
  position: absolute; top: 6px; left: 50%; transform: translateX(-50%);
  font-size: 8px; color: var(--text-muted); white-space: nowrap;
}

/* === 响应式 === */
@media (max-width: 1680px) {
  .dashboard-grid { grid-template-columns: 300px 1fr 300px; }
}
@media (max-width: 1440px) {
  .dashboard-grid { grid-template-columns: 280px 1fr 280px; }
}
@media (max-width: 1280px) {
  /* 退化为跳转到 /page */
  .dashboard-grid { display: none; }
  .fallback-message { display: flex; }
}
```

---

## 构建顺序

### P0-a 脚手架（1-2h）

1. 新建 `dashboard.html` 骨架（完整 HTML 结构如上）。
2. 新建 `dashboard.css` 核心布局（Grid + HUD 卡片 + 响应式）。
3. `flask_interface.py` 新增 `/dashboard` 路由。
4. 验收：
   - `GET /api/risk/dashboard` → 200，页面可见（空态）。
   - DevTools Console 无 404 错误。
   - Grid 布局正确：左340px / 中弹性 / 右340px。
   - 顶栏品牌文字 + 时钟正常显示。

### P0-b 数据核实（30min）

1. 在 `dashboard.js` 中先写一个 `runQuickDetect()`，只做 `dashApi('/demo-analyze', {text})` 然后 `console.log(res)`。
2. 用测试样本调用，人工核对返回结构与"已核实源码事实"一致。
3. 确认后写面板更新逻辑。

### P1 核心球体 + 顶栏（2-3h）

1. 实现 `RiskCoreRenderer`：Canvas 球体 + 四维弧 + 标签。
2. 实现 `updateTopBar()`：风险等级徽章 + 综合危害性 + 标签 + 条数。
3. 空态 / 过渡态 / 结果态三态切换。
4. 验收：
   - 空态：灰色微光球体 + "等待舆情样本输入"。
   - 检测后：球体按 verdict 变色 + 四弧按 confidence 展开。
   - 顶栏 KPI 数字正确。

### P2 检测面板 + 平台流（2-3h）

1. 实现 `DetectionPanel`：4 引擎卡片 + 置信度数字 + L1-L4 链路 + 进度条。
2. 实现 `PlatformFlowRenderer`：7 平台节点 + 数据量 + `/data-counts` 轮询。
3. 验收：
   - 检测后四引擎卡片分数正确、链路指示正确。
   - 平台节点显示数据量。
   - 悬停 tooltip 正常。

### P3 Agent 轨道（1-2h）

1. 实现 `AgentPipeline`：10 站轨道 + SSE 监听 + 状态更新。
2. 实现 `runFullAnalysis()`：串联 quickDetect → event-report/stream → governance-package/stream。
3. 验收：
   - 点击"完整分析" → 轨道逐站点亮。
   - 底栏显示当前 Agent 信息。
   - 全部完成后轨道全绿。

### P4 图谱 + 治理（2-3h）

1. 复用现有 ECharts 配置渲染传播图谱和知识图谱（升级大屏配色）。
2. 实现治理闭环面板：闭环进度条 + 复核队列 + 处置记录 + 导出。
3. 验收：
   - 完整分析后传播图谱和知识图谱正确渲染。
   - 治理闭环 8 阶段进度正确。
   - 复核/处置状态可交互更新。
   - Word/PDF 导出可用。

---

## 风险与对策

| # | 风险 | 对策 |
|---|---|---|
| 1 | Canvas 球体在小屏 GPU 上卡顿 | 用 `requestAnimationFrame` + 脏标记，仅数据变化时重绘；粒子数限制 100 |
| 2 | SSE 流中断导致面板卡在中间态 | 每个 SSE 连接加超时（30s 无事件则断开重试），面板有"部分完成"提示 |
| 3 | ECharts 图表在隐藏容器中初始化失败 | 图表初始化延迟到面板可见时；使用 `chart.resize()` 处理尺寸变化 |
| 4 | `/data-counts` 返回演示数据与真实数据混看 | 平台节点标注"演示"/"实时"标签 |
| 5 | 两个界面同时操作同一后端任务 | 大屏只使用 `/demo-analyze`（无状态），不与操作界面的任务冲突 |
| 6 | 字体 CDN 在内网不可用 | 大屏也使用 Rajdhani + JetBrains Mono（已在用），离线方案相同 |

---

## 验证（端到端）

1. `cd bettaFish_all && python -B -m RiskDetectionEngine.demo_server` 启动（端口 5055）。
2. 打开 `http://127.0.0.1:5055/api/risk/dashboard`。
3. **空态**：灰色球体微光 + "等待舆情样本输入" + 轨道全灰 + 时钟走动。
4. **快速检测**：粘贴测试样本 → 点击"运行检测" → 球体变色 + 四弧展开 + 四引擎面板亮起 + 顶栏 KPI 更新（< 2s）。
5. **完整分析**：点击"完整分析" → Agent 轨道逐站点亮（约 5-8s）→ 传播图谱/知识图谱渲染 → 治理闭环面板填充。
6. **图谱交互**：悬停传播图谱节点 → tooltip 显示 risk/evidence；悬停知识图谱实体 → tooltip 显示 type/risk。
7. **导出**：点击"导出 Word" → 文件下载成功。
8. **回归**：现有 `/api/risk/page` 5-Tab 界面不受影响（DevTools 确认无 JS/CSS 冲突）。
9. **性能**：Performance 录制 10s，Canvas RAF 稳定无丢帧；ECharts 交互流畅。
