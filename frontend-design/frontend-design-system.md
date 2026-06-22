# BettaFish 前端设计系统规范（POISS & Decision Generation）

> 本文档为 **POISS（舆论干预仿真系统）** 和 **Decision Generation（网络谣言与突发热点分析评估系统）** 的前端设计系统完整参考。两个系统共享同一套赛博朋克暗色主题设计语言，仅存在少量差异。新开发界面应严格遵循本规范。
>
> 最后更新：2026-05-07

---

## 目录

- [一、技术栈与文件结构](#一技术栈与文件结构)
- [二、设计系统规范](#二设计系统规范)
  - [2.1 色彩体系](#21-色彩体系)
  - [2.2 排版规范](#22-排版规范)
  - [2.3 布局与间距](#23-布局与间距)
  - [2.4 圆角、阴影与光效](#24-圆角阴影与光效)
  - [2.5 动画与过渡](#25-动画与过渡)
  - [2.6 响应式断点](#26-响应式断点)
  - [2.7 背景粒子效果](#27-背景粒子效果)
- [三、组件设计规范](#三组件设计规范)
  - [3.1 顶部导航栏](#31-顶部导航栏)
  - [3.2 Tab 切换系统](#32-tab-切换系统)
  - [3.3 卡片组件](#33-卡片组件)
  - [3.4 按钮系统](#34-按钮系统)
  - [3.5 表单组件](#35-表单组件)
  - [3.6 上传区域](#36-上传区域)
  - [3.7 列表容器](#37-列表容器)
  - [3.8 状态标签与徽章](#38-状态标签与徽章)
  - [3.9 进度条](#39-进度条)
  - [3.10 指标卡片](#310-指标卡片)
  - [3.11 Toast 通知](#311-toast-通知)
  - [3.12 图谱可视化](#312-图谱可视化)
  - [3.13 策略组件](#313-策略组件)
  - [3.14 迭代组件](#314-迭代组件)
  - [3.15 风险评估组件](#315-风险评估组件)
- [四、API 接口规范](#四api-接口规范)
  - [4.1 POISS API](#41-poiss-api)
  - [4.2 Decision API](#42-decision-api)
- [五、两个系统的差异对照表](#五两个系统的差异对照表)
- [附录：CSS 变量模板](#附录css-变量模板)

---

## 一、技术栈与文件结构

两个系统均采用**纯原生技术栈**，无前端框架依赖。

| 项目 | POISS | Decision Generation |
|------|-------|---------------------|
| HTML 模板 | Jinja2 (`poiss/app/templates/index.html`) | Jinja2 (`decision generation/templates/index.html`) |
| CSS | `poiss/app/static/css/poiss.css` (758行) | `decision generation/static/css/style.css` (1421行) |
| JavaScript | `poiss/app/static/js/poiss.js` (1392行) | `decision generation/static/js/app.js` (1479行) |
| 图表库 | ECharts 5.5.1 (CDN) | Chart.js (CDN) |
| 后端 | Flask/FastAPI | Flask/FastAPI |
| 字体 | Rajdhani + JetBrains Mono (Google Fonts CDN) | Rajdhani + JetBrains Mono (Google Fonts CDN) |

### 文件引入方式

```html
<!-- 两个系统共同的 head 引入 -->
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Rajdhani:wght@400;500;600;700&family=JetBrains+Mono:wght@300;400;500&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/static/css/xxx.css">

<!-- POISS 额外引入 ECharts -->
<script src="https://cdn.jsdelivr.net/npm/echarts@5.5.1/dist/echarts.min.js"></script>
<!-- Decision 额外引入 Chart.js -->
<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
```

### 页面架构

两个系统都是 **5-Tab 单页应用**：

```
┌──────────────────────────────────────────────────────────────┐
│  顶部导航栏 (fixed, 60px)   [品牌] [Tab1..Tab5] [状态灯]      │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│  主内容区 (max-width: 1400px, padding: 24px)                  │
│  ┌──────────┐  ┌──────────────────────────────────┐           │
│  │  左侧卡片  │  │         右侧卡片                  │           │
│  │ (表单/控制) │  │     (数据展示/图表)               │           │
│  └──────────┘  └──────────────────────────────────┘           │
│                                                              │
│  #particle-canvas (全屏背景粒子动画)                           │
└──────────────────────────────────────────────────────────────┘
```

---

## 二、设计系统规范

### 2.1 色彩体系

#### 2.1.1 CSS 自定义属性（`:root` 定义）

两个系统共享同一套核心变量，仅文本色有细微差异：

```css
:root {
  /* ── 背景层级（由深到浅） ── */
  --bg-primary:   #0A0E17;   /* 页面底色 */
  --bg-secondary: #111827;   /* 卡片/面板底色 */
  --bg-tertiary:  #1E293B;   /* 表单/子元素/输入框底色 */
  --bg-hover:     #253449;   /* 列表项悬停态 */

  /* ── 强调色（霓虹系） ── */
  --accent-cyan:   #00E5FF;  /* 主强调色 — 品牌青（交互焦点、高亮） */
  --accent-purple: #B388FF;  /* 辅助强调色 — 霓虹紫（分类、次级标记） */
  --accent-green:  #00E676;  /* 成功/在线/完成 */
  --accent-red:    #FF5252;  /* 危险/错误/失败 */
  --accent-orange: #FF9100;  /* 警告/待处理/P1优先 */
  --accent-yellow: #FFD600;  /* 提示/中等风险/P2优先 */

  /* ── 文本色级 ── */
  /* Decision: */
  --text-primary:   #E0E0E0;  /* 标题、主要信息 */
  --text-secondary: #9E9E9E;  /* 次要说明 */
  --text-muted:     #607080;  /* 占位符、辅助 */
  /* POISS (更亮): */
  /* --text-primary:   #F0F0F0; */
  /* --text-secondary: #B0BEC5; */
  /* --text-muted:     #8A9BAE; */

  /* ── 边框与光效 ── */
  --border-color: #1E3A5F;
  --border-glow:  rgba(0,229,255,0.15);
  --glow-cyan:    0 0 15px rgba(0,229,255,0.3);
  --glow-purple:  0 0 15px rgba(179,136,255,0.3);

  /* ── 字体 ── */
  --font-mono:    'JetBrains Mono', 'Fira Code', 'Consolas', monospace;
  --font-display: 'Rajdhani', 'Segoe UI', sans-serif;

  /* ── 基础度量 ── */
  --radius:      8px;
  --nav-height:  60px;
}
```

#### 2.1.2 颜色使用场景速查

| 颜色 | Hex | 典型用途 |
|------|-----|----------|
| 品牌青 | `#00E5FF` | 品牌标题、活跃 Tab、主按钮、指标数值、节点名称、关键词标签 |
| 霓虹紫 | `#B388FF` | 图谱节点分类标签、辅助按钮、热力图对比数据 |
| 成功绿 | `#00E676` | 状态灯（在线）、完成徽章、收敛标记、正向变化 |
| 警告橙 | `#FF9100` | 待处理徽章、P1优先级、帖子预览 |
| 危险红 | `#FF5252` | 错误/失败徽章、危险按钮、高风险、P0优先级 |
| 提示黄 | `#FFD600` | P2优先级、中等风险、维度指标 ≥40% |

#### 2.1.3 风险等级配色

```css
.risk-badge.risk-1 { background: rgba(0,230,118,0.15); color: #00E676; }  /* 一级 低风险 */
.risk-badge.risk-2 { background: rgba(0,229,255,0.15); color: #00E5FF; }  /* 二级 中低风险 */
.risk-badge.risk-3 { background: rgba(255,214,0,0.15); color: #FFD600; }  /* 三级 中风险 */
.risk-badge.risk-4 { background: rgba(255,145,0,0.15); color: #FF9100; }  /* 四级 高风险 */
.risk-badge.risk-5 { background: rgba(255,82,82,0.15); color: #FF5252; }  /* 五级 极高风险 */
```

#### 2.1.4 优先级配色

```css
.priority-badge.P0 { background: rgba(255,82,82,0.15);   color: #FF5252; }  /* 最高 */
.priority-badge.P1 { background: rgba(255,145,0,0.15);   color: #FF9100; }
.priority-badge.P2 { background: rgba(255,214,0,0.15);   color: #FFD600; }
.priority-badge.P3 { background: rgba(158,158,158,0.15); color: #9E9E9E; }  /* 最低 */
```

#### 2.1.5 状态配色

```css
/* 状态标签 */
.status-tag.running     { background: rgba(0,229,255,0.15); color: #00E5FF; }
.status-tag.completed   { background: rgba(0,230,118,0.15); color: #00E676; }
.status-tag.not_started { background: rgba(158,158,158,0.1); color: #9E9E9E; }
.status-tag.error       { background: rgba(255,82,82,0.15);  color: #FF5252; }

/* 列表徽章 (POISS) */
.badge-pending   { color: #FF9100; background: rgba(255,145,0,0.1);  border: 1px solid rgba(255,145,0,0.2); }
.badge-running   { color: #00E5FF; background: rgba(0,229,255,0.1);  border: 1px solid rgba(0,229,255,0.2); }
.badge-completed { color: #00E676; background: rgba(0,230,118,0.1);  border: 1px solid rgba(0,230,118,0.2); }
.badge-failed    { color: #FF5252; background: rgba(255,82,82,0.1);  border: 1px solid rgba(255,82,82,0.2); }
```

#### 2.1.6 策略分组配色

| 分组 | 颜色 | 用途 |
|------|------|------|
| 政府 (gov) | `var(--accent-cyan)` `#00E5FF` | 政府策略标题下划线、策略 Tab 分组 |
| 平台 (plt) | `var(--accent-purple)` `#B388FF` | 平台策略标题下划线 |
| 公众 (pub) | `var(--accent-green)` `#00E676` | 公众策略标题下划线 |

#### 2.1.7 图谱节点语义色（POISS ECharts）

```javascript
const semanticPalette = {
  'Person':        '#00E5FF',   // 人物 — 青色
  'Influencer':    '#00BFA5',   // 网红/KOL — 青绿
  'Organization':  '#FF9100',   // 组织 — 橙色
  'Topic':         '#40C4FF',   // 话题 — 浅蓝
  'Event':         '#E040FB',   // 事件 — 品红
  'PublicOpinion': '#F06292',   // 舆论群体 — 粉色
  'Concept':       '#CE93D8',   // 概念 — 浅紫
  'Sentiment':     '#FFD740',   // 情感 — 金色
  'Entity':        '#90A4AE',   // 默认 — 灰蓝
};

// 图谱边颜色
edgeColor: 'rgba(179,136,255,0.3)'  // 紫色半透明
edgeHighlightColor: 'rgba(255,145,0,0.7)'  // 高亮边 — 橙色
```

---

### 2.2 排版规范

#### 字体家族

| 用途 | 字体栈 | 使用场景 |
|------|--------|----------|
| **显示字体** | `'Rajdhani', 'Segoe UI', sans-serif` | 标题、导航、按钮、品牌名、所有 UI 文字 |
| **等宽字体** | `'JetBrains Mono', 'Fira Code', 'Consolas', monospace` | 数据数值、状态码、技术标签、表格内容、文件名、指标值 |

**分配原则：** 所有"给人看"的文字用 Rajdhani（display），所有"给机器看"的数据用 JetBrains Mono（mono）。具体使用场景对照：

| 元素 | 字体 |
|------|------|
| 品牌标题、导航 Tab、按钮文字 | `var(--font-display)` |
| 英文副标题、状态文字、卡片徽章 | `var(--font-mono)` |
| 表单输入框 | Decision: `var(--font-display)`, POISS: `var(--font-mono)` |
| 指标值、进度状态、参数值 | `var(--font-mono)` |
| 历史表格 td | `var(--font-mono)` |
| 历史表格 th | `var(--font-display)` |

#### 字号层级

| Token | 字号 | 字重 | 典型场景 |
|-------|------|------|----------|
| xl-value | `36px` | 700 | 风险仪表盘核心分数 |
| lg-value | `28px` | 700 | 高亮指标值 (`.metric-value.large`) |
| value | `22px` | 700 | 标准指标值 (POISS) |
| title-lg | `18px` | 700 | 卡片标题 h2、品牌标题、比较面板 h3 |
| title | `16px` | 600 | 卡片标题 h2 (Decision) |
| subtitle | `15px` | 600 | 导航 Tab (POISS)、场景标签、小标题 h3 |
| body | `14px` | 500 | 按钮文字、文件项、Toast、流程步骤标题 |
| body-sm | `13px` | 400 | 表单标签、上传提示、策略标题、热力图值、信息块 |
| caption | `12px` | 400 | 列表副标题、维度名称、策略详情、历史表格 td、图谱节点名 |
| tag | `11px` | 400 | 优先级徽章、状态标签、卡片徽章、图谱节点标签、场景统计 |
| micro | `10px` | 400 | 指标标签、热力表头、流程描述、信息标签 |
| nano | `9px` | 400 | 帖子类型徽章 |

---

### 2.3 布局与间距

#### 容器

```css
/* 导航栏 */
.top-nav {
  position: fixed;
  height: var(--nav-height); /* 60px */
  padding: 0 24px;
  z-index: 100;
}

/* 主内容区 */
.main-content {
  position: relative;
  z-index: 1;
  max-width: 1400px;
  margin: 0 auto;
  padding: 24px;           /* Decision: 24px */
  /* POISS: padding: calc(var(--nav-height) + 24px) 32px 32px */
}
```

#### 网格系统

```css
/* 标准双列（左窄右宽） */
.panel-grid {
  display: grid;
  grid-template-columns: 380px 1fr;  /* POISS */
  /* grid-template-columns: 1fr 1fr;   /* Decision 等宽双列 */
  gap: 20px;
}

/* 等宽双列 */
.panel-grid-wide {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 20px;
}

/* 策略三列 */
.strategy-columns {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 16px;
}

/* 迭代双列（左窄右宽） */
.iteration-layout {
  display: grid;
  grid-template-columns: 340px 1fr;
  gap: 20px;
}

/* 指标自适应网格 */
.metric-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); /* POISS */
  /* grid-template-columns: repeat(4, 1fr);                       /* Decision */
  gap: 10px;  /* POISS: 10px, Decision: 16px */
}

/* 维度条网格 */
.dim-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
  gap: 12px;
}

/* 场景卡片网格 */
.scenario-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(340px, 1fr));
  gap: 16px;
}

/* 图谱指标行 */
.graph-metrics-row {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 10px;
}

/* 图谱节点列表 */
.graph-node-list {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: 8px;
}
```

---

### 2.4 圆角、阴影与光效

#### 圆角体系

| 值 | 使用场景 |
|----|----------|
| `2px` | 进度条 |
| `3px` | 进度条填充、维度条、滚动条滑块 |
| `4px` | 文件项、边条目、场景策略项、帖子项、热力表格 td、徽章 |
| `6px` | **标准圆角** — 按钮、输入框、卡片(POISS)、指标块、信息块、Toast、导航 Tab、上传区(POISS) |
| `8px` | **卡片圆角** — `var(--radius)`，卡片(Decision)、上传区(Decision)、图谱容器、策略卡、场景卡 |
| `10px` | 策略计数器、风险徽章 |
| `12px` | 关键词标签 |
| `50%` | 状态圆点、步骤编号、滑块拇指、按钮脉冲 |

#### 阴影与光效

| 类型 | 值 | 使用场景 |
|------|-----|----------|
| 导航栏阴影 | `0 1px 20px rgba(0,229,255,0.06)` | `.top-nav` |
| 状态灯发光 | `0 0 8px var(--accent-green)` | 在线状态点 |
| 青色光晕 | `0 0 15px rgba(0,229,255,0.3)` | 活跃 Tab、主按钮悬停、高亮指标块 |
| 紫色光晕 | `0 0 15px rgba(179,136,255,0.3)` | 辅助按钮悬停 |
| 危险光晕 | `0 0 15px rgba(255,82,82,0.2)` | 危险按钮悬停 |
| 聚焦环 | `0 0 0 2px rgba(0,229,255,0.1)` | 输入框 focus |
| 滑块拇指 | `0 0 8px rgba(0,229,255,0.4)` | 滑块拖动手柄 |
| 迭代步骤点 | `0 0 6px rgba(0,229,255,0.5)` | 时间线步骤圆点 |
| 收敛步骤点 | `0 0 6px rgba(0,230,118,0.5)` | 收敛态圆点 |
| 指标值文字 | `0 0 12px rgba(0,229,255,0.3)` | 图谱指标值 (text-shadow) |

#### 导航栏底部渐变线

```css
/* Decision 独有 — 导航栏底部彩色渐变线 */
.top-nav::after {
  content: '';
  position: absolute;
  bottom: -1px; left: 0; right: 0;
  height: 1px;
  background: linear-gradient(90deg, transparent, var(--accent-cyan), var(--accent-purple), var(--accent-cyan), transparent);
  opacity: 0.5;
}
```

#### 卡片顶部渐变线

```css
/* Decision 独有 — 卡片顶部微光渐变线 */
.card::before {
  content: '';
  position: absolute;
  top: 0; left: 0; right: 0;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(0,229,255,0.3), transparent);
}
```

---

### 2.5 动画与过渡

#### 过渡效果

| 属性 | 时长 | 缓动 | 场景 |
|------|------|------|------|
| `all` | `0.2s` | linear | 策略项、子 Tab、图谱节点、列表项 |
| `all` | `0.25s` | ease | 导航 Tab、按钮 (Decision)、上传区、文本域 |
| `all` | `0.3s` | ease | Tab 面板、进度条填充、上传区 (POISS) |
| `width` | `0.3s` | ease | 进度条填充 |
| `width` | `0.8s` | ease | 维度条填充 |
| `border-color` | `0.2s` | — | 输入框、图谱节点 |
| `transform` | `0.15s` | — | 热力表格单元格悬停 |

#### 关键帧动画

```css
/* 1. 状态灯脉冲 — 两个系统共用 */
@keyframes pulse-dot {  /* POISS 中名为 pulse */
  0%, 100% { opacity: 1; }
  50%      { opacity: 0.4; }
}
/* 应用: .status-dot, animation: pulse-dot 2s infinite */

/* 2. Tab 面板淡入 — Decision 独有 */
@keyframes fadeIn {
  from { opacity: 0; transform: translateY(8px); }
  to   { opacity: 1; transform: translateY(0); }
}
/* 应用: .tab-panel.active, animation: fadeIn 0.3s ease */

/* 3. 拖拽边框脉冲 — Decision 独有 */
@keyframes borderPulse {
  0%, 100% { border-color: var(--accent-cyan); }
  50%      { border-color: var(--accent-purple); }
}
/* 应用: .upload-zone.drag-over, animation: borderPulse 1s infinite */

/* 4. 按钮水波纹 — Decision 独有 */
@keyframes btnPulse {
  0%   { width: 0; height: 0; opacity: 0.5; }
  100% { width: 200px; height: 200px; opacity: 0; }
}
/* 应用: .btn-primary .btn-pulse, animation: btnPulse 2.5s infinite */

/* 5. 扫描线 — Decision 独有 */
@keyframes scanline {
  0%   { left: -30px; }
  100% { left: 100%; }
}
/* 应用: .progress-scanline, animation: scanline 1.5s infinite */

/* 6. Toast 滑入 */
@keyframes slideIn {  /* POISS */
  from { opacity: 0; transform: translateX(40px); }
  to   { opacity: 1; transform: translateX(0); }
}
@keyframes toastIn {  /* Decision */
  from { opacity: 0; transform: translateX(40px); }
  to   { opacity: 1; transform: translateX(0); }
}

/* 7. Toast 滑出 — Decision 独有 */
@keyframes toastOut {
  from { opacity: 1; }
  to   { opacity: 0; transform: translateY(-10px); }
}
```

---

### 2.6 响应式断点

| 断点 | POISS 触发行为 | Decision 触发行为 |
|------|---------------|-------------------|
| `≤1024px` | — | 网格降为单列（panel-grid、strategy-columns、iteration-layout）；result-summary 降为 2 列；scenario-grid 降为 2 列 |
| `≤900px` | `.panel-grid` 降为单列；导航 Tab 横向滚动；隐藏英文副标题；padding 缩减 | — |
| `≤768px` | — | 导航缩略（隐藏品牌区）；result-summary 1~2 列；scenario-grid 单列；comparison-layout 单列；sub-tab-bar 横向滚动 |

---

### 2.7 背景粒子效果

两个系统都实现了全屏 Canvas 粒子背景，参数略有差异：

```javascript
// 共享参数
particleCount = 50 ~ 60;      // 粒子数量
speed = 0.3;                   // 最大速度 (±0.3)
radius = 0.5 ~ 2.0;           // 粒子半径
connectionDistance = 150;       // 连线距离阈值

// 粒子颜色
particleColor = 'rgba(0,229,255,0.15)';   // 青色半透明 (Decision)
particleColor = 'rgba(0,229,255,{o})';     // 随机透明度 0.1~0.4 (POISS)

// 连线颜色
lineColor = `rgba(0,229,255,${opacity})`;
// opacity = 0.06 * (1 - dist/150)  (Decision)
// opacity = 0.08 * (1 - dist/150)  (POISS)
```

---

## 三、组件设计规范

### 3.1 顶部导航栏

```css
.top-nav {
  position: fixed;
  top: 0; left: 0; right: 0;
  height: var(--nav-height);        /* 60px */
  background: rgba(10,14,23,0.92);  /* 半透明深色 */
  backdrop-filter: blur(12px);      /* 毛玻璃效果 */
  border-bottom: 1px solid var(--border-color);
  display: flex;
  align-items: center;
  padding: 0 24px;
  z-index: 100;
  box-shadow: 0 1px 20px rgba(0,229,255,0.06);
}
```

导航栏结构：

```
[品牌 Logo + 标题] ─── [Tab1 | Tab2 | Tab3 | Tab4 | Tab5] ─── [状态灯 + 文字]
     nav-brand                 nav-tabs                        nav-status
```

- 品牌标题：`font-size: 16~18px, font-weight: 700, color: var(--accent-cyan), letter-spacing: 1px`
- 品牌副标题：`font-size: 10~11px, font-family: var(--font-mono), color: var(--text-muted)`
- 状态灯：`width: 6~8px, height: 6~8px, border-radius: 50%, background: var(--accent-green), animation: pulse-dot 2s infinite`

---

### 3.2 Tab 切换系统

#### 主 Tab

```css
.nav-tab {
  background: transparent;
  border: 1px solid transparent;
  color: var(--text-secondary);
  font-family: var(--font-display);
  font-size: 14~15px;        /* POISS: 15px, Decision: 14px */
  font-weight: 500~600;      /* POISS: 600, Decision: 500 */
  padding: 8px 18px;
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.25s ease;
}

.nav-tab:hover {
  color: var(--accent-cyan);
  background: rgba(0,229,255,0.05~0.06);
}

.nav-tab.active {
  color: var(--accent-cyan);
  background: rgba(0,229,255,0.1);
  /* Decision: border-color: var(--accent-cyan); box-shadow: var(--glow-cyan) */
  /* POISS:   border-color: rgba(0,229,255,0.2); box-shadow: 0 0 10px rgba(0,229,255,0.1) */
}
```

#### 子 Tab（Decision 独有 — 风险评估页内）

```css
.sub-tab {
  padding: 6px 16px;
  border-radius: 6px 6px 0 0;  /* 顶部圆角 */
  color: var(--text-muted);
  font-size: 14px;
}

.sub-tab.active {
  color: var(--accent-cyan);
  border-color: var(--border-color);
  border-bottom-color: var(--bg-secondary);  /* 与卡片背景融合 */
  background: var(--bg-secondary);
}
```

#### Tab 面板切换

```css
.tab-panel { display: none; }
.tab-panel.active {
  display: block;
  animation: fadeIn 0.3s ease;  /* Decision 独有 */
}
```

---

### 3.3 卡片组件

| 属性 | POISS | Decision |
|------|-------|----------|
| 背景 | `rgba(17,24,39,0.7)` + `backdrop-filter: blur(8px)` | `var(--bg-secondary)` `#111827` |
| 边框 | `1px solid var(--border-color)` | 同左 |
| 圆角 | `var(--radius)` = 8px | 同左 |
| 内边距 | `20px` | 同左 |
| 顶部光线 | 无 | `::before` 1px 青色渐变线 |

```css
/* Decision 卡片（完整） */
.card {
  background: var(--bg-secondary);
  border: 1px solid var(--border-color);
  border-radius: var(--radius);
  padding: 20px;
  position: relative;
  overflow: hidden;
}
.card::before {
  content: '';
  position: absolute;
  top: 0; left: 0; right: 0;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(0,229,255,0.3), transparent);
}

/* POISS 卡片（毛玻璃变体） */
.card {
  background: rgba(17,24,39,0.7);
  backdrop-filter: blur(8px);
  border: 1px solid var(--border-color);
  border-radius: var(--radius);
  padding: 20px;
  overflow: hidden;
}
```

卡片头部：

```css
.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 16px;
  /* Decision: 无下边框 */
  /* POISS:   padding-bottom: 12px; border-bottom: 1px solid var(--border-color) */
}

.card-header h2 {
  font-size: 16~18px;  /* POISS: 18px, Decision: 16px */
  font-weight: 600~700;
  color: var(--text-primary);
}

.card-badge {
  font-family: var(--font-mono);
  font-size: 10~11px;
  color: var(--text-muted);       /* Decision */
  color: var(--accent-cyan);      /* POISS — 更亮 */
  letter-spacing: 0.5~1px;
  /* POISS: background + border + padding */
}
```

---

### 3.4 按钮系统

```css
/* Decision 按钮基础 */
.btn {
  font-family: var(--font-display);
  font-size: 13px;
  font-weight: 600;
  padding: 8px 20px;
  border-radius: 6px;
  border: 1px solid transparent;
  cursor: pointer;
  transition: all 0.25s ease;
  letter-spacing: 0.5px;
  position: relative;
  overflow: hidden;          /* Decision 独有 — 支持水波纹 */
}

/* POISS 按钮基础 */
.btn {
  padding: 10px 20px;
  border: none;
  border-radius: 6px;
  font-family: var(--font-display);
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s;
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

/* 禁用态 */
.btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}
```

#### 按钮变体

| 变体 | 类名 | 背景色 | 边框 | 文字色 | 悬停效果 |
|------|------|--------|------|--------|----------|
| **主要** | `.btn-primary` | Decision: `linear-gradient(135deg, rgba(0,229,255,0.15), rgba(0,229,255,0.05))` | `var(--accent-cyan)` | `var(--accent-cyan)` | 渐变加深 + 青色光晕 |
| | | POISS: `rgba(0,229,255,0.15)` | `1px solid rgba(0,229,255,0.3)` | `var(--accent-cyan)` | 背景加深 + 青色光晕 |
| **辅助** | `.btn-accent` | `linear-gradient(135deg, rgba(179,136,255,0.15), rgba(179,136,255,0.05))` | `var(--accent-purple)` | `var(--accent-purple)` | 渐变加深 + 紫色光晕 |
| **幽灵** | `.btn-ghost` | `transparent` | `var(--border-color)` | `var(--text-secondary)` | 边框变亮 + 文字变白 |
| **危险** | `.btn-danger` | `rgba(255,82,82,0.1~0.15)` | `var(--accent-red)` | `var(--accent-red)` | 背景加深 + 红色光晕 |
| **大按钮** | `.btn-lg` | (继承变体) | — | — | `padding: 12px 32px; font-size: 15px` |
| **小按钮** | `.btn-sm` | (继承变体) | — | — | `padding: 4px 12px; font-size: 11px` |

#### 按钮水波纹动画（Decision 独有）

```html
<button class="btn btn-primary">
  按钮文字
  <span class="btn-pulse"></span>
</button>
```

```css
.btn-pulse {
  position: absolute;
  top: 50%; left: 50%;
  width: 0; height: 0;
  border-radius: 50%;
  background: rgba(0,229,255,0.3);
  transform: translate(-50%, -50%);
  animation: none;
}

.btn-primary:not(:disabled) .btn-pulse {
  animation: btnPulse 2.5s infinite;
}
```

---

### 3.5 表单组件

```css
.form-group {
  margin-bottom: 14px;
}

.form-group label {
  display: block;
  font-size: 13px;
  font-weight: 600;
  color: var(--text-secondary);
  margin-bottom: 6px;
}

/* 输入框 / 文本域 / 下拉框 */
.form-group input,
.form-group textarea,
.form-group select {
  width: 100%;
  padding: 10px 14px;
  background: var(--bg-tertiary);        /* #1E293B */
  border: 1px solid var(--border-color); /* #1E3A5F */
  border-radius: 6px;
  color: var(--text-primary);
  font-size: 13px;
  outline: none;
  transition: border-color 0.2s;
  box-sizing: border-box;
}

/* 聚焦态 */
.form-group input:focus,
.form-group textarea:focus,
.form-group select:focus {
  border-color: var(--accent-cyan);
  box-shadow: 0 0 0 2px rgba(0,229,255,0.1);
}

/* POISS 中输入框用等宽字体 */
font-family: var(--font-mono);

/* Decision 中输入框用显示字体 */
font-family: var(--font-display);
```

#### 滑块组件（Decision 迭代 Tab）

```css
.slider {
  width: 100%;
  -webkit-appearance: none;
  height: 4px;
  background: var(--bg-tertiary);
  border-radius: 2px;
}

.slider::-webkit-slider-thumb {
  -webkit-appearance: none;
  width: 16px; height: 16px;
  border-radius: 50%;
  background: var(--accent-cyan);
  cursor: pointer;
  box-shadow: 0 0 8px rgba(0,229,255,0.4);
}
```

---

### 3.6 上传区域

```css
.upload-zone {
  border: 2px dashed var(--border-color);
  border-radius: var(--radius);
  padding: 32~40px 20px;    /* POISS: 32px, Decision: 40px */
  text-align: center;
  cursor: pointer;
  transition: all 0.3s ease;
  background: rgba(0,229,255,0.02~0.05);
}

.upload-zone:hover,
.upload-zone.drag-over {
  border-color: var(--accent-cyan);
  background: rgba(0,229,255,0.06);
  box-shadow: inset 0 0 30px rgba(0,229,255,0.05);  /* Decision */
}

/* Decision: 拖拽中边框脉冲动画 */
.upload-zone.drag-over {
  animation: borderPulse 1s infinite;
}

.upload-icon { margin-bottom: 12px; }
.upload-text { font-size: 14~15px; color: var(--text-secondary); }
.upload-hint { font-size: 11~12px; color: var(--text-muted); font-family: var(--font-mono); }
```

#### 文件列表项

```css
.file-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 6px 12px;
  border-radius: 4px;
  background: var(--bg-tertiary);
  margin-bottom: 4px;
  font-size: 12px;
  font-family: var(--font-mono);
}

.file-item-name { color: var(--accent-cyan); }
.file-item-size { color: var(--text-muted); }
.file-item-remove { background: none; border: none; color: var(--accent-red); cursor: pointer; }
```

---

### 3.7 列表容器

```css
/* 滚动列表容器 */
.list-container {
  max-height: 400px;
  overflow-y: auto;
}

/* 列表项 */
.list-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 14px;
  background: var(--bg-tertiary);
  border: 1px solid var(--border-color);
  border-radius: 6px;
  margin-bottom: 8px;
  cursor: pointer;
  transition: all 0.2s;
  overflow: hidden;
  gap: 10px;
}

.list-item:hover {
  border-color: rgba(0,229,255,0.3);
  background: var(--bg-hover);
}

.list-item-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.list-item-sub {
  font-size: 12px;
  color: var(--text-muted);
  font-family: var(--font-mono);
}
```

---

### 3.8 状态标签与徽章

参见 [2.1.3](#213-风险等级配色)、[2.1.4](#214-优先级配色)、[2.1.5](#215-状态配色)。这些标签/徽章使用统一的圆角药丸样式：

```css
.risk-badge, .priority-badge, .status-tag, .badge-* {
  display: inline-block;
  padding: 2px 8~10px;
  border-radius: 8~10px;
  font-size: 10~11px;
  font-weight: 600;
  font-family: var(--font-mono);
}
```

#### 关键词标签

```css
.kw-tag {
  padding: 3px 10px;
  background: rgba(0,229,255,0.08);
  border: 1px solid rgba(0,229,255,0.2);
  border-radius: 12px;
  font-size: 12px;
  color: var(--accent-cyan);
  font-family: var(--font-display);
}
```

---

### 3.9 进度条

| 属性 | POISS | Decision |
|------|-------|----------|
| 高度 | `6px` | `4px` |
| 圆角 | `3px` | `2px` |
| 填充渐变 | `linear-gradient(90deg, var(--accent-cyan), var(--accent-green))` 青→绿 | `linear-gradient(90deg, var(--accent-cyan), var(--accent-purple))` 青→紫 |
| 扫描线 | 无 | 有 (`animation: scanline 1.5s infinite`) |

```css
.progress-bar {
  width: 100%;
  height: 4~6px;
  background: var(--bg-tertiary);
  border-radius: 2~3px;
  overflow: hidden;
  position: relative;    /* Decision */
}

.progress-fill {
  height: 100%;
  background: linear-gradient(90deg, var(--accent-cyan), var(--accent-purple));
  border-radius: 2~3px;
  transition: width 0.3s ease;
}

/* Decision: 扫描线 */
.progress-scanline {
  position: absolute;
  top: 0; left: 0;
  width: 30px; height: 100%;
  background: linear-gradient(90deg, transparent, rgba(255,255,255,0.4), transparent);
  animation: scanline 1.5s infinite;
}
```

---

### 3.10 指标卡片

```css
/* 标准指标卡 */
.metric-card {
  background: var(--bg-tertiary);
  border: 1px solid var(--border-color);
  border-radius: 6px;
  padding: 10px;
  text-align: center;
}

.metric-value {
  font-family: var(--font-mono);
  font-size: 22px;           /* POISS */
  font-size: 18px;           /* Decision */
  font-weight: 700;
  color: var(--accent-cyan);
}

.metric-label {
  font-size: 11px;
  color: var(--text-muted);
  margin-top: 4px;
}

/* 图谱指标卡 (POISS) */
.graph-metric-value {
  font-family: var(--font-mono);
  font-size: 24px;
  font-weight: 700;
  color: var(--accent-cyan);
  text-shadow: 0 0 12px rgba(0,229,255,0.3);
}
```

---

### 3.11 Toast 通知

```css
/* 容器 */
#toast-container, .toast-container {
  position: fixed;
  top: calc(var(--nav-height) + 12~16px);
  right: 24px;
  z-index: 200;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

/* Toast 项 */
.toast {
  padding: 12px 20px;
  border-radius: 6px;
  font-size: 13~14px;
  font-family: var(--font-display);
  backdrop-filter: blur(8~12px);
  min-width: 240~280px;
  border: 1px solid;
}

/* 类型 */
.toast.success, .toast-success { background: rgba(0,230,118,0.1~0.15); border-color: rgba(0,230,118,0.3); color: var(--accent-green); }
.toast.error,   .toast-error   { background: rgba(255,82,82,0.1~0.15);  border-color: rgba(255,82,82,0.3);  color: var(--accent-red); }
.toast.info,    .toast-info    { background: rgba(0,229,255,0.1~0.15);  border-color: rgba(0,229,255,0.3);  color: var(--accent-cyan); }

/* 动画 */
/* POISS: */
animation: slideIn 0.3s ease;
/* Decision: */
animation: toastIn 0.3s ease, toastOut 0.3s ease 3.7s forwards;
```

Toast JavaScript 函数：

```javascript
// POISS — 3秒后淡出移除
function toast(message, type = 'info') {
  const el = document.createElement('div');
  el.className = `toast toast-${type}`;
  el.textContent = message;
  container.appendChild(el);
  setTimeout(() => { el.style.opacity = '0'; setTimeout(() => el.remove(), 300); }, 3000);
}

// Decision — 4秒后直接移除（CSS animation 自动淡出）
function toast(msg, type = 'info') {
  const el = document.createElement('div');
  el.className = `toast ${type}`;
  el.textContent = msg;
  container.appendChild(el);
  setTimeout(() => el.remove(), 4000);
}
```

---

### 3.12 图谱可视化（POISS ECharts）

#### 图谱布局参数

```javascript
{
  type: 'graph',
  layout: 'force',
  animation: true,
  animationDuration: 600,
  draggable: true,
  roam: true,
  zoom: 1,
  force: {
    repulsion: 280,       // 节点斥力
    edgeLength: [80, 200], // 边长范围
    gravity: 0.06,        // 重力
    friction: 0.6         // 摩擦系数
  }
}
```

#### 节点尺寸映射

```javascript
// 节点大小: 18~50px，根据度数（连接数）映射
const size = 18 + Math.round((degree / maxDegree) * 32);

// 字体大小: 7~15px，根据节点大小自适应
function adaptiveFontSize(size) {
  return Math.max(7, Math.min(15, Math.round(7 + (size - 18) * (8 / 32))));
}

// 名称截断: 根据节点大小决定最大长度
function adaptiveTruncate(name, size) {
  const maxLen = size < 25 ? 4 : size < 35 ? 6 : size < 45 ? 8 : 12;
  return name.length > maxLen ? name.substring(0, maxLen - 1) + '…' : name;
}
```

#### 节点交互 — 点击高亮

```javascript
// 点击节点:
//   - 该节点: 边框白色 4px, 阴影 30px 原色, 文字加粗
//   - 相邻节点: 边框青色 3px, 阴影 18px
//   - 非相邻节点: 透明度降至 30%, 文字降至 25%
//   - 连接边: 橙色 2.5px (高亮)
//   - 非连接边: 透明度降至 5%, 宽度 0.3px
// 再次点击或点击空白: 恢复原始状态
```

#### ECharts Tooltip 样式

```javascript
tooltip: {
  backgroundColor: 'rgba(17,24,39,0.95)',
  borderColor: '#1E3A5F',
  borderWidth: 1,
  textStyle: { color: '#E0E0E0', fontSize: 12, fontFamily: 'Rajdhani, sans-serif' },
}
```

---

### 3.13 策略组件

#### 策略列（Decision 三列分组）

```css
.strategy-columns {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 16px;
}

/* 分组标题下划线颜色 */
.strategy-header.gov { border-color: var(--accent-cyan); }    /* 政府 */
.strategy-header.plt { border-color: var(--accent-purple); }  /* 平台 */
.strategy-header.pub { border-color: var(--accent-green); }   /* 公众 */
```

#### 策略项

```css
.strategy-item {
  padding: 12px;
  background: var(--bg-tertiary);
  border-radius: 6px;
  margin-bottom: 8px;
  border-left: 3px solid var(--border-color);  /* 左侧优先级色条 */
  transition: all 0.2s ease;
}

.strategy-item:hover {
  background: var(--bg-hover);
  border-left-color: var(--accent-cyan);
}

/* 优先级色条 */
.strategy-item.priority-P0 { border-left-color: var(--accent-red); }
.strategy-item.priority-P1 { border-left-color: var(--accent-orange); }
.strategy-item.priority-P2 { border-left-color: var(--accent-yellow); }
.strategy-item.priority-P3 { border-left-color: var(--text-muted); }
```

#### 场景卡片（Decision 多场景策略）

```css
.scenario-card {
  background: var(--bg-secondary);
  border: 1px solid var(--border-color);
  border-radius: var(--radius);
  overflow: hidden;
  position: relative;
}

/* 顶部微光线 */
.scenario-card::before {
  background: linear-gradient(90deg, transparent, rgba(0,229,255,0.3), transparent);
}

.scenario-header {
  padding: 16px 16px 12px;
  border-bottom: 1px solid var(--border-color);
  background: rgba(0,229,255,0.02);
}

.scenario-body {
  padding: 12px 16px;
  max-height: 500px;
  overflow-y: auto;
}
```

#### 场景来源标签

```javascript
const sourceLabels = {
  'preset': '预设基线',
  'rule_based': '规则引擎',
  'llm_generated': 'AI生成',
  'user_input': '用户自定义',
};

const sourceColors = {
  'preset': 'var(--text-muted)',       // 灰色
  'rule_based': 'var(--accent-cyan)',  // 青色
  'llm_generated': 'var(--accent-purple)', // 紫色
  'user_input': 'var(--accent-green)', // 绿色
};
```

---

### 3.14 迭代组件（Decision）

#### 迭代时间线

```css
.iter-step {
  position: relative;
  padding: 8px 0 8px 20px;
  font-size: 12px;
  color: var(--text-secondary);
}

/* 步骤圆点 */
.iter-step::before {
  width: 8px; height: 8px;
  border-radius: 50%;
  background: var(--accent-cyan);
  box-shadow: 0 0 6px rgba(0,229,255,0.5);
}

/* 连接线 */
.iter-step::after {
  left: 3px;
  width: 2px;
  background: var(--border-color);
}

/* 收敛态 */
.iter-step.converged { color: var(--accent-green); }
.iter-step.converged::before { background: var(--accent-green); box-shadow: 0 0 6px rgba(0,230,118,0.5); }
```

#### 评分流程图

```css
.flow-step-num {
  width: 30px; height: 30px;
  border-radius: 50%;
  background: rgba(0,229,255,0.15);
  border: 1px solid var(--accent-cyan);
  color: var(--accent-cyan);
  font-weight: 700;
  font-size: 14px;
}
```

#### 异常横幅

```css
.anomaly-banner {
  padding: 10px 16px;
  background: rgba(255,152,0,0.1);
  border: 1px solid rgba(255,152,0,0.3);
  border-radius: 6px;
  color: #FFB74D;
  font-size: 13px;
}
```

---

### 3.15 风险评估组件（Decision）

#### SVG 仪表盘

```javascript
// 弧形参数
cx = 100, cy = 100, r = 80;
startAngle = Math.PI, endAngle = 0;  // 半圆

// 分数颜色映射
score >= 80 ? '#FF5252'   // 红
: score >= 60 ? '#FF9100' // 橙
: score >= 40 ? '#FFD600' // 黄
: score >= 20 ? '#00E5FF' // 青
: '#00E676';              // 绿
```

#### Chart.js 主题配置

所有 Chart.js 图表共享以下暗色主题：

```javascript
// 雷达图
{
  grid: { color: 'rgba(30,58,95,0.5)' },
  angleLines: { color: 'rgba(30,58,95,0.5)' },
  pointLabels: { color: '#9E9E9E', font: { family: "'Rajdhani', sans-serif", size: 12 } },
}

// 通用 Tooltip
{
  backgroundColor: 'rgba(17,24,39,0.95)',
  titleColor: '#00E5FF',
  bodyColor: '#E0E0E0',
  borderColor: '#1E3A5F',
  borderWidth: 1,
}

// 迭代趋势线颜色
{
  effectiveness: '#00E5FF',     // 青 — 策略有效性
  risk: '#FF5252',              // 红 — 预测风险
  coverage: '#B388FF',          // 紫 — 风险覆盖率
  relevance: '#00E676',         // 绿 — 策略相关性
}

// 双阶段对比条形图场景色
{
  baseline:    { bg: 'rgba(158,158,158,0.6)', border: '#9E9E9E' },  // 灰
  rule_based:  { bg: 'rgba(0,229,255,0.6)',   border: '#00E5FF' },  // 青
  llm_generated: { bg: 'rgba(179,136,255,0.6)', border: '#B388FF' }, // 紫
  user_custom: { bg: 'rgba(255,183,77,0.6)',   border: '#FFB74D' }, // 橙
}
```

---

## 四、API 接口规范

### 4.1 POISS API

基础调用方式：原生 `fetch()`，返回 JSON。

| 模块 | 端点 | 方法 | 说明 |
|------|------|------|------|
| **项目** | `/api/graph/project/list` | GET | 列出项目 |
| | `/api/graph/project/create` | POST | 创建项目 |
| | `/api/graph/project/{id}` | GET | 获取项目详情 |
| | `/api/graph/project/{id}` | DELETE | 删除项目 |
| **图谱** | `/api/graph/list/{projectId}` | GET | 列出项目下图谱 |
| | `/api/graph/data/{graphId}` | GET | 获取图谱数据（nodes, edges） |
| | `/api/graph/upload` | POST (multipart) | 上传图谱 JSON 文件 |
| **本体** | `/api/graph/ontology/generate` | POST (multipart) | 生成本体 |
| | `/api/graph/build` | POST | 构建图谱 |
| | `/api/graph/task/{taskId}` | GET | 轮询构建任务状态 |
| **仿真** | `/api/simulation/create` | POST | 创建仿真 |
| | `/api/simulation/prepare` | POST | 准备仿真环境 |
| | `/api/simulation/prepare/status` | POST | 查询准备进度 |
| | `/api/simulation/start` | POST | 启动仿真 |
| | `/api/simulation/stop` | POST | 停止仿真 |
| | `/api/simulation/{id}` | GET | 获取仿真状态 |
| | `/api/simulation/{id}/run-status` | GET | 获取运行状态（轮询） |
| | `/api/simulation/list` | GET | 列出仿真 |
| | `/api/simulation/history` | GET | 获取历史仿真 |
| **策略** | `/api/strategy/suite/create` | POST | 创建策略套件 |
| | `/api/strategy/suite/list` | GET | 列出套件 |
| | `/api/strategy/suite/{id}/status` | GET | 获取套件状态 |
| | `/api/strategy/suite/{id}/stop` | POST | 停止套件 |
| **干预** | `/api/intervention/types` | GET | 获取干预类型 |
| | `/api/intervention/manual/execute` | POST | 执行手动干预 |
| | `/api/intervention/{id}/history` | GET | 获取干预历史 |
| | `/api/intervention/{id}/summary` | GET | 获取干预摘要 |
| **终止** | `/api/termination/emergency/{suiteId}` | POST | 紧急停止 |
| **报告** | `/api/report/generate` | POST | 生成报告 |
| | `/api/report/{id}` | GET | 获取报告 |
| | `/api/report/by-suite/{suiteId}` | GET | 获取套件下报告 |

**轮询模式：** 图谱构建 (3s 间隔, 120 次)、仿真运行状态 (3s 间隔)、仿真准备 (5s 间隔, 120 次)

---

### 4.2 Decision API

基础调用方式：原生 `fetch()`，返回 JSON，错误时抛出异常。

| 模块 | 端点 | 方法 | 说明 |
|------|------|------|------|
| **分析** | `/api/v1/analyze` | POST (multipart) | 上传文件并分析 |
| **会话** | `/api/v1/session/{sid}` | GET | 获取会话基础信息 |
| | `/api/v1/session/{sid}/detail` | GET | 获取会话详情（含 assessment, strategies） |
| | `/api/v1/session/{sid}/report` | GET | 下载 Word 报告（返回 blob） |
| | `/api/v1/session/{sid}/export` | GET | 导出数据（返回 blob） |
| | `/api/v1/session/{sid}` | DELETE | 删除会话 |
| | `/api/v1/sessions` | GET | 列出所有会话 |
| **风险评估** | `/api/v1/session/{sid}/risk/decomposition` | GET | 风险维度分解 |
| | `/api/v1/session/{sid}/comparison` | GET | 双阶段对比数据 |
| | `/api/v1/session/{sid}/assessment/flowchart` | GET | 评分流程步骤 |
| **策略** | `/api/v1/session/{sid}/strategy-plan` | POST | 生成多场景策略方案 |
| | `/api/v1/session/{sid}/strategy-plan` | GET | 获取已生成策略方案 |
| **迭代** | `/api/v1/session/{sid}/iterate` | POST | 启动迭代模拟 |
| | `/api/v1/session/{sid}/iterate/stop` | POST | 停止迭代 |
| | `/api/v1/session/{sid}/iterate/status` | GET | 获取迭代状态（轮询） |
| | `/api/v1/session/{sid}/iterate/chart` | GET | 获取迭代图表数据 |
| | `/api/v1/session/{sid}/iteration/strategy-scores` | GET | 策略评分（热力图） |
| | `/api/v1/session/{sid}/iteration/metrics` | GET | 迭代指标 |
| **健康** | `/api/v1/health` | GET | 服务器健康检查 |

**轮询模式：** 迭代状态 (1.5s 间隔)

---

## 五、两个系统的差异对照表

| 特性 | POISS | Decision Generation |
|------|-------|---------------------|
| **CSS 行数** | 758 | 1421 |
| **JS 行数** | 1392 | 1479 |
| **图表库** | ECharts 5.5.1 | Chart.js |
| **卡片背景** | `rgba(17,24,39,0.7)` + `backdrop-filter: blur(8px)` 毛玻璃 | `var(--bg-secondary)` `#111827` 实色 |
| **卡片顶部光线** | 无 | `::before` 1px 青色渐变 |
| **导航底部光线** | 无 | `::after` 青→紫渐变线 |
| **卡片头部** | 带下边框分割线 | 无分割线 |
| **卡片徽章** | 青色高亮 (`--accent-cyan`) | 灰色低调 (`--text-muted`) |
| **文本色** | 更亮：`#F0F0F0` / `#B0BEC5` / `#8A9BAE` | 较暗：`#E0E0E0` / `#9E9E9E` / `#607080` |
| **进度条** | 6px 高，青→绿渐变 | 4px 高，青→紫渐变 + 扫描线动画 |
| **主面板网格** | `380px 1fr`（左窄右宽） | `1fr 1fr`（等宽） |
| **按钮** | `border: none`，实色背景 + 边框 | `border: 1px solid`，渐变背景 + 水波纹动画 |
| **Toast 消失** | JS 3s 后 opacity→0 | CSS 动画 3.7s 后自动淡出上移 |
| **表单输入字体** | `var(--font-mono)` 等宽 | `var(--font-display)` 显示字体 |
| **品牌标题** | 18px, text-shadow 无 | 16px, text-shadow 青色发光 |
| **粒子透明度** | 随机 0.1~0.4, 连线 0.08 | 固定 0.15, 连线 0.06 |
| **Tab 切换动画** | 无淡入 | `fadeIn 0.3s` |
| **导航 Tab 字号** | 15px, font-weight 600 | 14px, font-weight 500 |
| **活跃 Tab** | 较弱边框 `rgba(0,229,255,0.2)` | 强边框 `var(--accent-cyan)` + 光晕 |
| **响应式断点** | 900px | 1024px + 768px |
| **--accent-yellow** | 未定义 | `#FFD600` |
| **子 Tab 系统** | 无 | 有（风险评估页内） |
| **上传区拖拽动画** | 无 | `borderPulse` 青紫交替 |
| **图谱节点** | 完整的力导向图 + 点击高亮 | 无图谱 |
| **风险仪表盘** | 无 | SVG 弧形仪表盘 |
| **策略分组** | 无（策略以列表形式） | 三列分组（政府/平台/公众） |
| **迭代模拟** | 无 | 完整的参数滑块 + 趋势图 + 热力图 |
| **多场景卡片** | 无 | 场景卡片网格 + 帖子预览 |
| **评分流程图** | 无 | 垂直步骤时间线 |

---

## 附录：CSS 变量模板

将以下代码复制到新项目 `:root` 中即可获得一致的视觉基础：

```css
:root {
  /* 背景 */
  --bg-primary:   #0A0E17;
  --bg-secondary: #111827;
  --bg-tertiary:  #1E293B;
  --bg-hover:     #253449;

  /* 强调色 */
  --accent-cyan:   #00E5FF;
  --accent-purple: #B388FF;
  --accent-green:  #00E676;
  --accent-red:    #FF5252;
  --accent-orange: #FF9100;
  --accent-yellow: #FFD600;

  /* 文本 */
  --text-primary:   #E0E0E0;
  --text-secondary: #9E9E9E;
  --text-muted:     #607080;

  /* 边框与光效 */
  --border-color: #1E3A5F;
  --border-glow:  rgba(0,229,255,0.15);
  --glow-cyan:    0 0 15px rgba(0,229,255,0.3);
  --glow-purple:  0 0 15px rgba(179,136,255,0.3);

  /* 字体 */
  --font-mono:    'JetBrains Mono', 'Fira Code', 'Consolas', monospace;
  --font-display: 'Rajdhani', 'Segoe UI', sans-serif;

  /* 基础度量 */
  --radius:      8px;
  --nav-height:  60px;
}
```

HTML `<head>` 引入：

```html
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Rajdhani:wght@400;500;600;700&family=JetBrains+Mono:wght@300;400;500&display=swap" rel="stylesheet">
```

---

*本文档基于 POISS 和 Decision Generation 系统源码直接生成，覆盖全部 CSS 变量、组件样式、API 端点、图表配置和交互行为。*
