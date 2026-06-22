# Decision Generation & MiroFish 模块分析、修改计划与前端报告

---

## 第一部分：系统性模块分析

### 1.1 Decision Generation 模块分析

#### 1.1.1 文件结构与代码组织

```
decision generation/
├── main.py              (206行)  CLI入口，5步管道编排
├── api_server.py        (294行)  Flask REST API，会话式分析服务
├── doc_parser.py        (1126行) 文档解析器（DOCX/DOC/MD/PDF）
├── assessment.py        (419行)  定量风险评估引擎
├── strategy.py          (333行)  多层级策略生成器
├── report_generator.py  (885行)  DOCX/PDF报告生成器
├── mirofish_bridge.py   (324行)  MiroFish模拟桥接层
├── gui.py               (434行)  Tkinter桌面GUI
├── utils.py             (1312行) 工具函数库（关键词/正则/NLP）
├── mirofish_data/       (13个JSON) 模拟数据持久化目录
├── verify_result.json   验证输出样本
├── 1.md / 2.md          示例输入报告
└── requirements.txt     依赖清单
```

#### 1.1.2 核心算法实现

**文档解析流水线** (`doc_parser.py`):
- 格式适配：DOCX → python-docx / DOC → win32com转换 / PDF → pdfplumber / MD → 自定义正则解析器
- 文本预处理：`TextPreprocessor` → 归一化、去噪、分句分段
- 实体提取：`EnhancedEntityExtractor` → 正则模式 + jieba词性标注 双轨提取（人名/机构/地点/主题）
- 事件分类：`_classify_event_type` → 16类事件关键词计数 + 谣言/网暴专项加权
- 关键词提取：jieba TF-IDF 或降级到词频统计
- 因果/时序关系提取：正则匹配中文关联词模式
- 自适应配置：根据文本长度自动切换 short(<500) / medium(<5000) / long(>=5000) 处理模式

**风险评估引擎** (`assessment.py`):
- 5维加权评分模型：
  - 传播范围 (spread_scope): 平台数×35% + 涉及人数×35% + 地域范围×30% → 0-10分
  - 传播速度 (spread_speed): 速度关键词 + 时间密度加成 + 数量加成 → 0-5分
  - 内容敏感度 (content_sensitivity): 6维度(政治/经济/社会/公共卫生/安全/灾害) × 维度覆盖乘数 → 0-10分
  - 社会影响 (social_impact): 严重程度×50% + 广度×30% + 高影响关键词×20% → 0-10分
  - 潜在危害 (potential_hazard): 上述四维加权复合 → 1-5级
- 综合风险评分公式：`spread_scope×0.25 + spread_speed_norm×0.15 + sensitivity×0.20 + social_impact×0.25 + hazard_norm×0.15` × 10 → 0-100分
- 风险等级映射：0-100 → 5级 (极低/较低/中等/较高/极高)

**策略生成器** (`strategy.py`):
- 三级策略体系：
  - 政府级（3-4条）：官方信息发布、专家解读、溯源追查、监测启动(风险>=3)
  - 平台级（2条）：内容审核、澄清推送
  - 公众级（2条）：媒体素养、多方核实
- 时间维度：短期行动(0-2h/2-6h/6-24h) + 长期行动(1-7天)
- 优先级矩阵：P0-P3四级排序

**报告生成器** (`report_generator.py`):
- 三种报告模式：
  - 谣言模式：谣言摘要 → 传播分析 → 反制策略 → 影响评估 → 评论筛查 → 结论
  - 热点事件模式：概述 → 处置策略 → 影响分析 → 评论筛查 → 实施方案
  - 态势模式：核心动态 → 关键要素 → 评估
- matplotlib雷达图可视化
- 评论筛查：5类不当言论(妄议/谣言/网暴/煽动/侮辱) × 严重程度 × 法律依据 × 处置策略

#### 1.1.3 数据处理流程

```
输入文件(.docx/.doc/.md/.pdf)
  │
  ▼
DocumentParser.parse()
  ├── 文本预处理 → TextPreprocessor.process()
  ├── 实体提取 → EnhancedEntityExtractor.extract_all()
  ├── 关键词提取 → _extract_keywords() (jieba TF-IDF)
  ├── 事件分类 → _classify_event_type() (16类关键词匹配)
  ├── 因果关系 → extract_causal_relations() (正则匹配)
  ├── 时序关系 → extract_temporal_relations() (正则匹配)
  └── 结构化摘要 → _generate_summary()
  │
  ▼ structured_info (dict)
  │
RiskAssessor.assess()
  ├── 传播范围 → _calc_spread_scope()
  ├── 传播速度 → _calc_spread_speed()
  ├── 内容敏感度 → _calc_content_sensitivity()
  ├── 社会影响 → _calc_social_impact()
  ├── 潜在危害 → _calc_potential_hazard()
  └── 综合风险 → _calc_comprehensive_risk()
  │
  ▼ assessment (dict)
  │
StrategyGenerator.generate()
  ├── 政府策略 → _gen_government_strategies()
  ├── 平台策略 → _gen_platform_strategies()
  ├── 公众策略 → _gen_public_strategies()
  ├── 短期行动 → _gen_short_term_actions()
  ├── 长期行动 → _gen_long_term_actions()
  └── 优先级矩阵 → _gen_priority_matrix()
  │
  ▼ strategies (dict)
  │
ReportGenerator.generate()
  ├── 模式检测 → _detect_report_mode()
  ├── DOCX生成 → 模式特定生成器
  ├── 雷达图 → _generate_radar_chart()
  └── PDF转换 → _convert_to_pdf()
  │
  ▼ output.docx / output.pdf
```

#### 1.1.4 API接口清单

| 方法 | 路由 | 功能 | 输入 | 输出 |
|------|------|------|------|------|
| GET | `/api/v1/health` | 健康检查 | - | `{status, timestamp, version}` |
| POST | `/api/v1/analyze` | 文件分析 | multipart file | `{session_id, event_type, risk_score, risk_level, keywords, strategy_count}` |
| GET | `/api/v1/session/<id>` | 获取会话 | - | `{session_id, event_type, risk_score, iteration_status}` |
| GET | `/api/v1/session/<id>/report` | 下载报告 | - | DOCX文件流 |
| POST | `/api/v1/session/<id>/iterate` | 启动迭代 | `{max_iterations, convergence_threshold}` | `{session_id, status}` |
| POST | `/api/v1/session/<id>/iterate/stop` | 停止迭代 | - | `{session_id, status}` |
| GET | `/api/v1/session/<id>/iterate/status` | 迭代状态 | - | `{iterations[], current_iteration, final_result}` |
| GET | `/api/v1/session/<id>/iterate/chart` | 迭代图表数据 | - | `{labels, datasets{effectiveness, predicted_risk, initial_risk}}` |
| GET | `/api/v1/sessions` | 会话列表 | - | `{sessions[], total}` |
| DELETE | `/api/v1/session/<id>` | 删除会话 | - | `{status}` |

---

### 1.2 MiroFish 模块分析

#### 1.2.1 文件结构与代码组织

```
MiroFish/
├── backend/
│   ├── app/
│   │   ├── __init__.py          Flask应用工厂
│   │   ├── config.py            配置管理（Zep/OASIS/LLM）
│   │   ├── api/
│   │   │   ├── graph.py         知识图谱API（本体生成、图谱构建）
│   │   │   ├── simulation.py    模拟API（实体读取、环境准备、运行）
│   │   │   └── report.py        报告API（生成、状态、对话）
│   │   ├── models/
│   │   │   ├── project.py       项目持久化（JSON文件存储）
│   │   │   └── task.py          任务管理（异步任务状态追踪）
│   │   ├── services/
│   │   │   ├── graph_builder.py          知识图谱构建引擎
│   │   │   ├── ontology_generator.py     LLM驱动的本体生成
│   │   │   ├── oasis_profile_generator.py OASIS代理画像生成
│   │   │   ├── simulation_manager.py     模拟生命周期管理
│   │   │   ├── simulation_runner.py      OASIS平台模拟执行
│   │   │   ├── simulation_config_generator.py 模拟配置生成
│   │   │   ├── simulation_ipc.py         模拟进程间通信
│   │   │   ├── report_agent.py           LLM报告生成Agent
│   │   │   ├── text_processor.py         文本处理服务
│   │   │   ├── zep_entity_reader.py      Zep知识图谱实体读取
│   │   │   ├── zep_graph_memory_updater.py 图谱记忆更新
│   │   │   └── zep_tools.py              Zep工具集
│   │   └── utils/
│   │       ├── file_parser.py    文件解析
│   │       ├── llm_client.py     LLM客户端封装
│   │       ├── logger.py         日志工具
│   │       └── retry.py          重试机制
│   ├── scripts/                  独立运行脚本
│   └── run.py                    后端入口
│
├── frontend/
│   ├── src/
│   │   ├── main.js               Vue应用入口
│   │   ├── App.vue               根组件
│   │   ├── router/index.js       6条路由
│   │   ├── api/                  API调用层
│   │   │   ├── index.js          Axios实例+拦截器
│   │   │   ├── graph.js          图谱API (5个函数)
│   │   │   ├── simulation.js     模拟API (25+个函数)
│   │   │   └── report.js         报告API (7个函数)
│   │   ├── store/
│   │   │   └── pendingUpload.js  跨页面状态传递
│   │   ├── i18n/
│   │   │   └── index.js          国际化（中/英）
│   │   ├── views/                6个页面视图
│   │   │   ├── Home.vue          首页（文件上传+需求输入）
│   │   │   ├── MainView.vue      Step1 图谱构建
│   │   │   ├── SimulationView.vue Step2 环境设置
│   │   │   ├── SimulationRunView.vue Step3 模拟运行
│   │   │   ├── ReportView.vue    Step4 报告生成
│   │   │   └── InteractionView.vue Step5 交互对话
│   │   └── components/           7个核心组件
│   │       ├── GraphPanel.vue    D3.js力导向图（1423行）
│   │       ├── HistoryDatabase.vue 历史记录（1342行）
│   │       ├── Step1GraphBuild.vue  本体生成+图谱构建
│   │       ├── Step2EnvSetup.vue    代理配置+平台设置（2605行）
│   │       ├── Step3Simulation.vue  双平台时间线模拟（1254行）
│   │       ├── Step4Report.vue      报告生成+工具调用（5162行）
│   │       ├── Step5Interaction.vue 交互聊天（2585行）
│   │       └── LanguageSwitcher.vue  语言切换
│   └── package.json              Vue 3 + D3.js + Vite
│
└── locales/                      i18n翻译文件（zh/en）
```

#### 1.2.2 核心算法与架构

**知识图谱构建** (`ontology_generator.py` + `graph_builder.py`):
- 输入文档 → LLM生成实体/关系类型本体 → Zep图数据库存储
- 支持实体类型过滤、边信息富化
- D3.js v7力导向图前端可视化

**OASIS模拟引擎** (`simulation_runner.py` + `simulation_manager.py`):
- 双平台模拟：Twitter（信息广场）+ Reddit（话题社区）
- 基于Zep知识图谱生成代理画像（OasisProfileGenerator）
- LLM驱动的代理行为决策
- 异步任务管理（TaskManager追踪状态）

**报告Agent** (`report_agent.py`):
- LLM Agent架构，使用6种工具：
  - `insight_forge` — 深度事实挖掘
  - `panorama_search` — 全景搜索
  - `interview_agents` — 代理访谈
  - `quick_search` — 快速检索
  - `get_graph_statistics` — 图谱统计
  - `get_entities_by_type` — 实体查询
- 流式生成（轮询agent-log/console-log）
- 支持后续交互式对话（chatWithReport）

**模拟数据模型**:
```python
# 模拟状态
SimulationState:
  simulation_id: str
  project_id: str
  status: SimulationStatus  # preparing/ready/running/completed/failed
  config: SimulationConfig  # rounds, minutes_per_round, platforms
  profiles: List[AgentProfile]  # 代理画像列表
  posts: List[SimulatedPost]  # 模拟帖子
  actions: List[AgentAction]  # 代理行为

# 代理行为类型
ActionType: CREATE_POST | REPOST | LIKE_POST | CREATE_COMMENT |
            QUOTE_POST | FOLLOW | SEARCH_POSTS | UPVOTE/DOWNVOTE_POST |
            DO_NOTHING
```

#### 1.2.3 MiroFish前端API接口清单

| 分类 | 方法 | 路由 | 功能 |
|------|------|------|------|
| 图谱 | POST | `/api/graph/ontology/generate` | 生成本体 |
| 图谱 | POST | `/api/graph/build` | 构建图谱 |
| 图谱 | GET | `/api/graph/task/<taskId>` | 任务状态 |
| 图谱 | GET | `/api/graph/data/<graphId>` | 图谱数据 |
| 图谱 | GET | `/api/graph/project/<projectId>` | 项目信息 |
| 模拟 | POST | `/api/simulation/create` | 创建模拟 |
| 模拟 | POST | `/api/simulation/prepare` | 准备环境 |
| 模拟 | POST | `/api/simulation/prepare/status` | 准备状态 |
| 模拟 | GET | `/api/simulation/<id>` | 获取模拟 |
| 模拟 | GET | `/api/simulation/<id>/profiles` | 代理画像 |
| 模拟 | POST | `/api/simulation/start` | 启动模拟 |
| 模拟 | POST | `/api/simulation/stop` | 停止模拟 |
| 模拟 | GET | `/api/simulation/<id>/run-status` | 运行状态 |
| 模拟 | GET | `/api/simulation/<id>/posts` | 模拟帖子 |
| 模拟 | GET | `/api/simulation/<id>/timeline` | 时间线 |
| 模拟 | GET | `/api/simulation/<id>/agent-stats` | 代理统计 |
| 模拟 | GET | `/api/simulation/<id>/actions` | 代理行为 |
| 模拟 | POST | `/api/simulation/interview/batch` | 批量访谈 |
| 模拟 | GET | `/api/simulation/history` | 历史记录 |
| 报告 | POST | `/api/report/generate` | 生成报告 |
| 报告 | GET | `/api/report/generate/status` | 生成状态 |
| 报告 | GET | `/api/report/<id>/agent-log` | Agent日志 |
| 报告 | GET | `/api/report/<id>/console-log` | 控制台日志 |
| 报告 | GET | `/api/report/<id>` | 获取报告 |
| 报告 | POST | `/api/report/chat` | 报告对话 |

---

### 1.3 两个模块与 BettaFish 的关系现状

```
                    ┌─────────────────────┐
                    │   BettaFish 主系统    │
                    │                     │
                    │  InsightEngine ───┐ │
                    │  MediaEngine     │ │
                    │  QueryEngine     │ ├──► ReportEngine ──► HTML报告
                    │  ForumEngine     │ │
                    └──────────────────┘ │
                                         │
    ┌────────────────────────────────────┘
    │ 当前状态：三个系统完全独立，无集成
    ▼
┌──────────────────┐          ┌──────────────────┐
│ Decision Gen     │  内嵌桥接  │ MiroFish         │
│                  │◄────────►│                  │
│ doc_parser       │ mirofish │ 知识图谱构建       │
│ assessment       │ _bridge  │ OASIS双平台模拟   │
│ strategy         │          │ LLM报告Agent     │
│ report_generator │          │ D3.js前端可视化   │
│                  │          │                  │
│ Flask API :5000  │          │ Flask API :5001  │
└──────────────────┘          └──────────────────┘

问题：Decision Gen的mirofish_bridge是随机数模拟器
      MiroFish是独立的完整模拟系统（Zep+OASIS）
      两者之间没有真正连接
```

---

## 第二部分：修改方向计划

### 2.1 数据流总体规划

```
┌────────────┐    ┌───────────────┐    ┌──────────┐    ┌──────────────┐
│ BettaFish  │───►│ Decision Gen  │───►│ MiroFish │───►│ 效果评估板块   │
│ 舆情分析    │    │ 决策生成       │    │ 未来预测  │    │ EffectEval   │
│            │    │              │    │          │    │              │
│ InsightE.  │    │ 解析报告      │    │ 接收策略  │    │ 分析前后对比  │
│ ReportE.   │    │ 风险评估      │    │ 模拟推演  │    │ 生成评估报告  │
│ HTML/MD报告 │    │ 策略推荐      │    │ 预测结果  │    │ 反馈迭代建议  │
└────────────┘    └───────┬───────┘    └──────────┘    └──────┬───────┘
                          │                                    │
                          │         ◄──── 迭代反馈 ◄───────┘
                          │    基于评估结果调整策略
                          └────────────────────────────────────┘
```

### 2.2 修改项 M1：MiroFish 接收 BettaFish 报告数据

**现状问题**：MiroFish 的输入是用户上传的文档文件（PDF/MD/TXT），经 `text_processor.py` → `ontology_generator.py` 构建知识图谱。它无法直接接收 BettaFish 生成的结构化分析结果。

**修改方案**：

新建桥接服务 `backend/app/services/bettafish_bridge.py`：

```python
class BettaFishBridge:
    """接收BettaFish舆情分析报告，转换为MiroFish可用的输入格式"""

    def parse_analysis_report(self, report_data: dict) -> dict:
        """解析BettaFish ReportEngine输出（HTML/MD报告 + IR JSON）

        输入: {
            "report_id": "rpt_xxx",
            "html_content": "...",
            "ir_data": {...},          # ReportEngine IR schema
            "sentiment_summary": {...}, # 情感分析结果
            "label_summary": {...},     # 内容标注结果
            "key_findings": {...}       # 关键发现
        }

        输出: {
            "text_content": "...",      # 提取的纯文本（用于知识图谱构建）
            "entities": [...],          # 预提取的实体列表
            "relations": [...],         # 预提取的关系列表
            "sentiment_data": {...},    # 情感数据（用于代理画像）
            "risk_indicators": [...]    # 风险指标（用于模拟配置）
        }
        """

    def convert_to_project_input(self, parsed_data: dict) -> dict:
        """转换为MiroFish Project的标准输入格式

        复用 MiroFish 现有的 /api/graph/ontology/generate 接口
        但跳过文件上传，直接传入结构化数据
        """
```

新增 API 端点 `backend/app/api/bettafish.py`：

```
POST /api/bettafish/import-report     # 导入BettaFish分析报告
POST /api/bettafish/import-decision   # 导入Decision Gen的决策方案
GET  /api/bettafish/status/<task_id>  # 导入状态查询
```

**修改文件**：
| 文件 | 操作 | 说明 |
|------|------|------|
| `backend/app/services/bettafish_bridge.py` | 新建 | BettaFish数据解析与转换 |
| `backend/app/api/bettafish.py` | 新建 | 导入接口路由 |
| `backend/app/__init__.py` | 修改 | 注册新蓝图 |
| `backend/app/services/ontology_generator.py` | 修改 | 支持从结构化数据直接生成本体（跳过文件上传） |

---

### 2.3 修改项 M2：MiroFish 接收 Decision Generation 策略数据

**现状问题**：Decision Generation 的 `mirofish_bridge.py` 是一个随机数模拟器（`random.uniform`），不是真正调用 MiroFish 的 OASIS 引擎。

**修改方案**：

重写 `decision generation/mirofish_bridge.py`，使其真正调用 MiroFish 后端 API：

```python
class MirofishBridgeV2:
    """连接真正的MiroFish模拟引擎"""

    def __init__(self, mirofish_api_url="http://localhost:5001"):
        self.api_url = mirofish_api_url
        self.session = requests.Session()

    def export_to_mirofish(self, structured_info, assessment, strategies):
        """将Decision Gen输出导出到MiroFish

        1. 调用 POST /api/bettafish/import-decision 导入决策数据
        2. 调用 POST /api/graph/ontology/generate 触发图谱构建
        3. 等待图谱构建完成
        4. 返回 project_id
        """

    def run_simulation(self, project_id, config):
        """启动OASIS模拟

        1. POST /api/simulation/create
        2. POST /api/simulation/prepare
        3. 轮询准备状态
        4. POST /api/simulation/start
        5. 轮询运行状态
        6. 获取时间线、代理行为数据
        7. 返回模拟结果
        """

    def generate_prediction_report(self, simulation_id):
        """生成预测报告

        1. POST /api/report/generate
        2. 轮询报告生成状态
        3. GET /api/report/<id> 获取报告
        4. 返回结构化预测结果
        """
```

**修改文件**：
| 文件 | 操作 | 说明 |
|------|------|------|
| `decision generation/mirofish_bridge.py` | 重写 | 替换随机模拟器为真实API调用 |
| `decision generation/api_server.py` | 修改 | 添加MiroFish连接配置，更新迭代接口 |

---

### 2.4 修改项 M3：MiroFish 未来事件模拟流程优化

**现状**：MiroFish 已有完整的模拟流水线（图谱→环境→模拟→报告），但其输入仅来自用户上传的文档。

**修改方案**：

在现有 5 步流水线之前增加"策略注入"步骤：

```
原始流程: 文档上传 → 图谱构建 → 环境设置 → 模拟运行 → 报告
增强流程: BettaFish报告/Decision策略导入 → 图谱构建 → 策略注入 → 环境设置 → 模拟运行 → 预测报告
```

在 `simulation_config_generator.py` 中增加策略参数：

```python
def generate_config_with_strategies(graph_data, strategies, risk_assessment):
    """基于Decision Gen的策略生成模拟配置

    新增字段:
    - strategy_injection: 将政府/平台/公众策略编码为模拟事件
    - risk_threshold: 基于风险评估调整模拟参数（轮次、代理数量等）
    - monitoring_targets: 指定需要重点监测的代理/话题
    """
```

**修改文件**：
| 文件 | 操作 | 说明 |
|------|------|------|
| `backend/app/services/simulation_config_generator.py` | 修改 | 增加策略感知的配置生成 |
| `backend/app/services/oasis_profile_generator.py` | 修改 | 基于策略生成带有特定立场的代理 |
| `backend/app/api/simulation.py` | 修改 | 增加 `strategy_data` 参数 |

---

### 2.5 修改项 M4：效果评估板块接口设计

**新建模块** `evaluation/`（独立模块，可被任一系统调用）：

```
evaluation/
├── __init__.py
├── engine.py           # 核心评估引擎
├── comparator.py       # 前后对比分析器
├── timeline_builder.py # 事件脉络构建器
├── api.py              # Flask API
└── models.py           # 数据模型
```

**核心接口设计**：

```python
class EvaluationEngine:
    """效果评估引擎"""

    def evaluate_intervention(
        self,
        baseline_data: dict,      # 干涉前的BettaFish分析结果
        post_data: dict,          # 干涉后的BettaFish分析结果
        strategies: dict,         # Decision Gen生成的策略
        simulation_results: dict, # MiroFish模拟结果
    ) -> dict:
        """综合评估干涉效果

        返回: {
            "evaluation_id": "eval_xxx",
            "overall_score": 0.75,           # 综合效果评分 0-1
            "metrics": {
                "risk_reduction": 0.32,       # 风险降低比例
                "sentiment_improvement": 0.15,# 情感改善度
                "spread_containment": 0.68,   # 传播遏制度
                "strategy_effectiveness": {   # 各策略效果
                    "government": 0.8,
                    "platform": 0.6,
                    "public": 0.7
                }
            },
            "timeline": {                     # 事件脉络
                "before": [...],              # 干涉前关键事件
                "intervention": [...],        # 干涉措施
                "after": [...],               # 干预后变化
                "causal_chain": [...]         # 因果链分析
            },
            "recommendations": [              # 迭代建议
                {
                    "target": "decision_generation",
                    "type": "strategy_adjustment",
                    "suggestion": "建议增强平台级内容审核策略...",
                    "priority": "high",
                    "data_reference": "eval_xxx/metrics/platform"
                }
            ],
            "report": {                       # 评估报告
                "html_content": "...",
                "summary": "..."
            }
        }
        """

    def build_causal_timeline(self, events: list) -> dict:
        """构建事件因果脉络

        输入: 按时间排列的事件列表（来自BettaFish + MiroFish）
        输出: {
            "nodes": [{event_id, label, timestamp, type}],
            "edges": [{source, target, relation, confidence}],
            "phases": ["发酵期", "爆发期", "干涉期", "回落期", "评估期"]
        }
        """
```

**API接口**：

```
POST /api/v1/evaluation/create          # 创建评估任务
GET  /api/v1/evaluation/<id>            # 获取评估结果
GET  /api/v1/evaluation/<id>/timeline   # 获取事件脉络
GET  /api/v1/evaluation/<id>/report     # 获取评估报告
POST /api/v1/evaluation/<id>/feedback   # 提交反馈到Decision Gen
```

---

### 2.6 修改项 M5：效果评估 → Decision Generation 报告返回路径

**数据流设计**：

```
EvaluationEngine.evaluate_intervention()
  │
  ├── 生成 recommendations[]
  │    └── 每条建议: {target, type, suggestion, priority, data_reference}
  │
  ▼
POST /api/v1/evaluation/<id>/feedback
  │
  ▼
Decision Generation 接收反馈
  │
  ├── api_server.py 新增端点:
  │   POST /api/v1/session/<id>/feedback
  │   接收: {evaluation_id, recommendations[], metrics}
  │
  ▼
StrategyGenerator.adjust_from_feedback(strategies, feedback)
  │
  ├── 标记效果差的策略为"需优化"
  ├── 根据建议生成替代策略
  ├── 调整优先级
  └── 重新触发 mirofish_bridge → 新一轮模拟
```

**修改文件**：
| 文件 | 操作 | 说明 |
|------|------|------|
| `decision generation/strategy.py` | 修改 | 新增 `adjust_from_feedback()` 方法 |
| `decision generation/api_server.py` | 修改 | 新增 `/feedback` 端点 |
| `decision generation/mirofish_bridge.py` | 修改 | 支持基于反馈的增量模拟 |

---

### 2.7 修改项 M6：Decision Generation 迭代优化

**闭环迭代架构**：

```
┌──────────────────────────────────────────────────────────────┐
│                      迭代优化闭环                              │
│                                                              │
│  ① BettaFish分析 ──► ② Decision Gen策略                      │
│       ▲                      │                               │
│       │                      ▼                               │
│  ⑦ 重新分析 ◄── ⑥ Decision Gen调整策略 ◄── ⑤ 反馈           │
│                               ▲              │               │
│                               │              ▼               │
│                          ④ 效果评估 ◄── ③ MiroFish模拟       │
│                                                              │
└──────────────────────────────────────────────────────────────┘
```

**迭代引擎增强**（重写 `IterationEngine`）：

```python
class IterationEngineV2:
    """增强的迭代引擎 — 连接真实MiroFish模拟和效果评估"""

    def __init__(self, config):
        self.mirofish = MirofishBridgeV2(config.mirofish_url)
        self.evaluator = EvaluationEngine()
        self.max_iterations = config.max_iterations
        self.convergence_threshold = config.convergence_threshold

    async def run_iteration_loop(self, initial_data):
        """完整的迭代循环

        for i in range(max_iterations):
            # 1. 运行MiroFish模拟
            sim_result = self.mirofish.run_simulation(...)

            # 2. 效果评估
            evaluation = self.evaluator.evaluate_intervention(
                baseline=initial_data.bettafish_report,
                post=sim_result.predicted_state,
                strategies=current_strategies,
                simulation=sim_result
            )

            # 3. 检查收敛
            if evaluation.overall_score >= self.convergence_threshold:
                break

            # 4. 根据反馈调整策略
            current_strategies = StrategyGenerator.adjust_from_feedback(
                current_strategies, evaluation.recommendations
            )

        return final_report
        """
```

---

## 第三部分：前端制作报告

### 3.1 整体导航与布局设计

#### 3.1.1 全局导航架构

```
┌─────────────────────────────────────────────────────────────────┐
│  BettaFish 舆情态势感知系统                        [暗色科技主题] │
├──────────┬──────────────────────────────────────────────────────┤
│          │                                                      │
│ 侧边导航  │              主内容区域                               │
│          │                                                      │
│ ◆ 数据获取 │  根据当前路由显示对应页面                               │
│   ├ 爬取任务│                                                      │
│   ├ 任务监控│  统一的面包屑导航: 数据获取 > 舆情分析 > 决策生成 > ...    │
│   ├ 数据浏览│                                                      │
│   └ 登录管理│  底部状态栏: 系统状态 | 连接状态 | 当前时间 | 版本号       │
│          │                                                      │
│ ◆ 舆情分析 │                                                      │
│   ├ 分析总览│                                                      │
│   ├ 情感分析│                                                      │
│   ├ 内容标注│                                                      │
│   └ 分析报告│                                                      │
│          │                                                      │
│ ◆ 决策生成 │                                                      │
│   ├ 策略推荐│                                                      │
│   ├ 风险评估│                                                      │
│   └ 迭代历史│                                                      │
│          │                                                      │
│ ◆ 未来预测 │                                                      │
│   ├ 模拟配置│                                                      │
│   ├ 模拟运行│                                                      │
│   └ 预测报告│                                                      │
│          │                                                      │
│ ◆ 效果评估 │                                                      │
│   ├ 评估总览│                                                      │
│   ├ 事件脉络│                                                      │
│   └ 迭代反馈│                                                      │
│          │                                                      │
│ ─────── │                                                      │
│ ◆ 系统设置│                                                      │
│          │                                                      │
└──────────┴──────────────────────────────────────────────────────┘
```

#### 3.1.2 设计规范（科技风）

**配色方案**（沿用现有BettaFish设计规范并扩展）：
```scss
:root {
  // 主色调
  --bg-primary: #0A0E17;            // 深空蓝背景
  --bg-secondary: #0D1B2A;          // 次级背景
  --bg-card: rgba(13, 27, 42, 0.8); // 半透明卡片

  // 模块专属强调色
  --accent-crawl: #00E5FF;          // 数据获取 — 青色
  --accent-analysis: #7C4DFF;       // 舆情分析 — 紫色
  --accent-decision: #FF6D00;       // 决策生成 — 橙色
  --accent-mirofish: #00E676;       // 未来预测 — 绿色
  --accent-evaluation: #FFD600;     // 效果评估 — 金色

  // 状态色
  --status-success: #00E676;
  --status-warning: #FF9100;
  --status-error: #FF5252;
  --status-info: #00E5FF;

  // 文字层级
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
  --glow-orange: 0 0 10px rgba(255, 109, 0, 0.3);
}
```

---

### 3.2 决策生成（Decision Generation）前端设计

#### 3.2.1 策略推荐页 `/decision/strategies`

```
┌──────────────────────────────────────────────────────────────┐
│  决策生成 — 策略推荐                             [决策生成模块] │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐      │
│  │ 综合风险  │ │ 事件类型  │ │ 策略总数  │ │ 迭代轮次  │      │
│  │ 72/100   │ │ 网络谣言  │ │ 9条      │ │ 3/5      │      │
│  │ ████████░│ │ 网爆事件  │ │ P0:3 P1:4│ │ ▲ 收敛中  │      │
│  └──────────┘ └──────────┘ └──────────┘ └──────────┘      │
│                                                              │
│  ┌─── 策略优先级矩阵 ──────────────────────────────────────┐ │
│  │                                                        │ │
│  │  P0 紧急                                               │ │
│  │  ├─ [政府] 官方信息发布 — 风险覆盖85% ████████░  效果好  │ │
│  │  ├─ [政府] 溯源追查 — 追踪谣言源头 ███████░░   待验证  │ │
│  │  └─ [政府] 增强针对性措施（第3轮新增） ██████░░░  优化中  │ │
│  │                                                        │ │
│  │  P1 重要                                               │ │
│  │  ├─ [平台] 内容审核加强 ████████░░  效果好              │ │
│  │  ├─ [平台] 澄清推送 ██████░░░░  中等                  │ │
│  │  ├─ [公众] 媒体素养宣传 █████░░░░  优化中              │ │
│  │  └─ [公众] 多方核实引导 ██████░░░░  中等               │ │
│  │                                                        │ │
│  │  P2/P3 常规                                            │ │
│  │  └─ [政府] 监测系统激活 ████████░░  效果好              │ │
│  └────────────────────────────────────────────────────────┘ │
│                                                              │
│  ┌─── 时间线行动方案 ───────────────────────────────────────┐ │
│  │                                                        │ │
│  │  0-2小时: 发布官方声明 → 专家评论 → 启动监测             │ │
│  │  2-6小时: 平台审核 → 澄清推送 → 话题引导                │ │
│  │  6-24小时: 持续监测 → 效果评估 → 策略调整               │ │
│  │  1-7天:  长期跟踪 → 舆情复盘 → 经验总结                 │ │
│  └────────────────────────────────────────────────────────┘ │
│                                                              │
│  [启动迭代模拟]  [导出DOCX报告]  [发送到MiroFish预测]         │
│                                                              │
└──────────────────────────────────────────────────────────────┘
```

**数据绑定**：
- 统计卡片 ← `GET /api/v1/session/<id>` → `risk_score`, `risk_level`, `event_type`
- 策略矩阵 ← `strategies` 对象中的 `government[]`, `platform[]`, `public[]`，按 `priority` 排序
- 模拟有效性条 ← `mirofish_bridge.run_simulation()` → `strategy_scores[].simulated_effectiveness`
- 行动时间线 ← `strategies.short_term_actions` + `long_term_actions`

**交互**：
- 点击策略卡片展开详细步骤
- 拖拽调整策略优先级
- "启动迭代模拟" → `POST /api/v1/session/<id>/iterate` → 实时显示迭代进度
- "发送到MiroFish" → 调用 MiroFishBridgeV2 API

#### 3.2.2 风险评估详情页 `/decision/assessment`

**组件**：
- **风险雷达图** (ECharts Radar): 5维评分可视化（传播范围/传播速度/内容敏感度/社会影响/潜在危害）
- **风险趋势图** (ECharts Line): 迭代过程中风险评分的变化曲线
- **评估流程图**: 展示10步评估流程的步骤节点图
- **事件分类标签**: 16类事件标签（高亮当前分类）
- **影响分析矩阵**: 各影响类别的严重程度热力图

#### 3.2.3 迭代历史页 `/decision/iterations`

```
┌──────────────────────────────────────────────────────────────┐
│  迭代历史                                         [决策生成] │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌─── 收敛曲线 ────────────────────────────────────────────┐ │
│  │  有效性 ▲                                        ● 0.87 │ │
│  │         │                                   ●           │ │
│  │         │                            ●                  │ │
│  │         │                      ●                         │ │
│  │         │  ●                                              │ │
│  │         │                                                 │ │
│  │  风险   │  ─ ─ ─ ─ ─ ─ 初始风险线 ─ ─ ─ ─ ─ ─ ─       │ │
│  │         │  ●━━━━━━●━━━━━━●━━━━━━●━━━━━━●━━━━           │ │
│  │         └──────────────────────────────────► 迭代轮次    │ │
│  │                                                         │ │
│  │  ─ 策略有效性  ─ 预测风险评分  ┄ 初始风险基准             │ │
│  └─────────────────────────────────────────────────────────┘ │
│                                                              │
│  ┌─── 迭代详情表 ───────────────────────────────────────────┐ │
│  │ 轮次 │ 有效性 │ 预测风险 │ 策略数 │ 状态  │ 操作         │ │
│  │  1   │ 0.54   │ 58.2    │  7     │ 完成  │ [查看][回放]  │ │
│  │  2   │ 0.68   │ 42.1    │  8     │ 完成  │ [查看][回放]  │ │
│  │  3   │ 0.79   │ 31.5    │  8     │ 完成  │ [查看][回放]  │ │
│  │  4   │ 0.87   │ 22.8    │  9     │ 收敛✓ │ [查看][回放]  │ │
│  └──────────────────────────────────────────────────────────┘ │
│                                                              │
│  ┌─── 策略调整历史 ────────────────────────────────────────┐ │
│  │  第2轮: +新增"增强针对性措施" (P0)                       │ │
│  │  第3轮: ↑"溯源追查" P1→P0, "媒体素养" 优化             │ │
│  │  第4轮: ↑"澄清推送" P2→P1                              │ │
│  └──────────────────────────────────────────────────────────┘ │
│                                                              │
└──────────────────────────────────────────────────────────────┘
```

**数据绑定**：
- 收敛曲线 ← `GET /api/v1/session/<id>/iterate/chart` → `datasets.effectiveness.data` + `predicted_risk.data`
- 迭代表 ← `GET /api/v1/session/<id>/iterate/status` → `iterations[]`
- 策略调整 ← `iteration.history[].prediction.recommendations` + `_adjust_strategies` 的变更记录

---

### 3.3 预测功能（MiroFish）前端设计

#### 3.3.1 模拟配置页 `/prediction/config`

```
┌──────────────────────────────────────────────────────────────┐
│  未来预测 — 模拟配置                               [预测模块] │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│  数据来源:                                                    │
│  ┌─────────────────┐  ┌──────────────────┐                  │
│  │ ○ BettaFish报告  │  │ ○ Decision策略   │                  │
│  │ ○ 上传文档       │  │ ○ 历史记录       │                  │
│  └─────────────────┘  └──────────────────┘                  │
│                                                              │
│  ┌─── 已导入数据预览 ──────────────────────────────────────┐ │
│  │  报告: "华为享界S9舆情分析报告"                          │ │
│  │  实体: 华为, 享界S9, 余承东, 比亚迪, 特斯拉            │ │
│  │  关系: 竞争(享界S9, 特斯拉), 发布(华为, 享界S9)...      │ │
│  │  风险: 72/100 (较高)  策略: 9条                         │ │
│  └─────────────────────────────────────────────────────────┘ │
│                                                              │
│  ┌─── 模拟参数 ────────────┐  ┌─── 知识图谱预览 ────────┐  │
│  │ 模拟轮次: [10] [自动]   │  │                         │  │
│  │ 每轮时长: [60] 分钟     │  │   [D3.js力导向图]       │  │
│  │ 代理数量: [20] [自动]   │  │                         │  │
│  │ 平台: ☑Twitter ☑Reddit │  │   节点: 45 边: 78       │  │
│  │ 情感注入: [高关注度]    │  │   [放大查看]             │  │
│  └─────────────────────────┘  └─────────────────────────┘  │
│                                                              │
│  [开始构建图谱]  [直接启动模拟]                               │
│                                                              │
└──────────────────────────────────────────────────────────────┘
```

#### 3.3.2 模拟运行页 `/prediction/simulation`

**核心展示**（复用MiroFish现有 Step3Simulation.vue 设计风格）：
- **双平台时间线**: Twitter(左) + Reddit(右)，中间为时间轴
- **实时数据面板**: 当前轮次、代理活跃度、话题热度
- **行为统计图**: CREATE_POST/REPOST/LIKE/COMMENT 行为分布饼图
- **情感变化折线**: 各轮次的代理情感变化趋势
- **代理详情弹窗**: 点击代理节点查看画像、行为历史、立场分析

#### 3.3.3 预测报告页 `/prediction/report`

```
┌──────────────────────────────────────────────────────────────┐
│  预测报告                                        [预测模块] │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌─── 报告大纲 ─────┐  ┌─── 报告内容 ──────────────────┐  │
│  │ ▶ 1. 事件概述    │  │                                │  │
│  │   2. 舆论态势    │  │  [报告Agent实时生成中...]       │  │
│  │   3. 模拟发现    │  │                                │  │
│  │   4. 预测场景    │  │  工具调用:                     │  │
│  │   5. 策略建议    │  │  ● InsightForge [执行中...]    │  │
│  │   6. 风险预警    │  │  ○ PanoramaSearch              │  │
│  │                  │  │  ○ InterviewAgents             │  │
│  │ ─── 工具日志 ─── │  │                                │  │
│  │ [12:30:01] 规划  │  │  当前章节: 事件概述             │  │
│  │ [12:30:15] 工具  │  │  ████████░░ 80%                │  │
│  │ [12:30:22] 生成  │  │                                │  │
│  └──────────────────┘  └────────────────────────────────┘  │
│                                                              │
│  [生成评估报告]  [发送到效果评估]  [与报告Agent对话]          │
│                                                              │
└──────────────────────────────────────────────────────────────┘
```

---

### 3.4 效果评估板块前端设计

#### 3.4.1 评估总览页 `/evaluation/overview`

```
┌──────────────────────────────────────────────────────────────┐
│  效果评估 — 总览                                 [评估模块] │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐      │
│  │ 综合评分  │ │ 风险降幅  │ │ 情感改善  │ │ 传播遏制  │      │
│  │ 0.75     │ │ -32%     │ │ +15%     │ │ 68%      │      │
│  │ ████░ 效果│ │ ▼ 良好   │ │ ▲ 改善   │ │ ● 达标   │      │
│  └──────────┘ └──────────┘ └──────────┘ └──────────┘      │
│                                                              │
│  ┌─── 策略效果对比 ────────────────────────────────────────┐ │
│  │                                                        │ │
│  │  政府策略  ████████████████░░░░  80%  效果显著          │ │
│  │  平台策略  ████████████░░░░░░░░  60%  有待加强          │ │
│  │  公众策略  █████████████░░░░░░░  70%  效果良好          │ │
│  │                                                        │ │
│  │  [详细对比 ▼]                                           │ │
│  └────────────────────────────────────────────────────────┘ │
│                                                              │
│  ┌─── 干涉前后对比 ────────────────────────────────────────┐ │
│  │                                                        │ │
│  │  风险评分:  72 ━━━━━━━━━━━━━━━━━━━━► 48.5  [-32.5%]   │ │
│  │  负面情感:  35% ━━━━━━━━━━━━━━━━━► 28%    [-7%]       │ │
│  │  传播指数:  8.5 ━━━━━━━━━━━━━━━━━► 3.2    [-62%]      │ │
│  │  谣言数量:  5   ━━━━━━━━━━━━━━━━━► 1      [-80%]      │ │
│  │                                                        │ │
│  └────────────────────────────────────────────────────────┘ │
│                                                              │
│  [查看事件脉络]  [导出评估报告]  [反馈到决策生成]             │
│                                                              │
└──────────────────────────────────────────────────────────────┘
```

#### 3.4.2 事件脉络分析页 `/evaluation/timeline`

```
┌──────────────────────────────────────────────────────────────┐
│  事件脉络分析                                     [评估模块] │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌─── 事件脉络图 ──────────────────────────────────────────┐ │
│  │                                                        │ │
│  │  [发酵期]        [爆发期]       [干涉期]    [回落期]     │ │
│  │  ─────●─────────────●──────────●────────●─────●──       │ │
│  │       │             │          │        │     │          │ │
│  │   初始帖文      转发爆发     策略执行   效果显现  评估    │ │
│  │       │             │          │        │     │          │ │
│  │       ▼             ▼          ▼        ▼     ▼          │ │
│  │   [详情卡]      [详情卡]    [策略卡]  [数据卡] [报告]    │ │
│  │                                                        │ │
│  │  ── 因果关系链 ── 策略介入点 ── 效果反馈线              │ │
│  └────────────────────────────────────────────────────────┘ │
│                                                              │
│  ┌─── 因果关系分析 ────────────────────────────────────────┐ │
│  │                                                        │ │
│  │  初始帖文 ──引发→ 舆论发酵 ──触发→ 平台审核             │ │
│  │              └──导致→ 谣言扩散 ──触发→ 官方声明         │ │
│  │  官方声明 ──抑制→ 谣言传播 ──改善→ 公众认知             │ │
│  │  平台审核 ──减少→ 负面内容 ──提升→ 整体情感             │ │
│  │                                                        │ │
│  │  [置信度: 0.82]  [数据支持: 145条证据]                  │ │
│  └────────────────────────────────────────────────────────┘ │
│                                                              │
│  ┌─── 阶段数据对比 ────────────────────────────────────────┐ │
│  │  阶段   │ 风险分 │ 负面% │ 传播度 │ 关键事件            │ │
│  │  发酵期 │ 45     │ 20%  │ 3.2    │ 首篇帖文出现         │ │
│  │  爆发期 │ 72     │ 35%  │ 8.5    │ KOL转发、谣言出现    │ │
│  │  干涉期 │ 65     │ 30%  │ 6.1    │ 官方声明、平台审核   │ │
│  │  回落期 │ 48     │ 22%  │ 3.8    │ 舆论趋于理性         │ │
│  │  评估期 │ 48     │ 20%  │ 3.2    │ 效果确认             │ │
│  └────────────────────────────────────────────────────────┘ │
│                                                              │
└──────────────────────────────────────────────────────────────┘
```

#### 3.4.3 迭代反馈页 `/evaluation/feedback`

**核心功能**：
- 展示效果评估 → Decision Generation 的反馈建议
- 每条建议的状态追踪（待处理/已采纳/已拒绝）
- 反馈执行后的效果追踪
- 完整迭代闭环的流程图可视化

---

### 3.5 模块间数据流可视化

#### 3.5.1 全局流程图组件 `FlowVisualization.vue`

```
┌──────────────────────────────────────────────────────────────┐
│  系统数据流全景图                                             │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌──────────┐     ┌──────────┐     ┌──────────┐            │
│  │ 数据获取  │────▶│ 舆情分析  │────▶│ 决策生成  │            │
│  │ MindSpider│     │ BettaFish│     │ Decision │            │
│  └──────────┘     └──────────┘     └────┬─────┘            │
│       │                                  │                   │
│       │           ┌──────────┐           │                   │
│       │           │ 未来预测  │◀──────────┘                   │
│       │           │ MiroFish │                               │
│       │           └────┬─────┘                               │
│       │                │                                     │
│       │           ┌────▼─────┐                               │
│       └──────────▶│ 效果评估  │                               │
│                   │  Eval   │──── 反馈循环 ───▶ 决策生成      │
│                   └──────────┘                               │
│                                                              │
│  ● 数据节点(活跃中)  ○ 数据节点(待激活)  → 数据流向           │
│  ── 实时数据传输     ┄ 计划中接口       ⟲ 迭代反馈             │
│                                                              │
│  当前活跃流: MindSpider → BettaFish → Decision Gen           │
│  数据记录: 190条内容 / 6917条评论 / 1份分析报告               │
│                                                              │
└──────────────────────────────────────────────────────────────┘
```

#### 3.5.2 实时数据流指示器

每个模块在侧边导航旁显示：
- **活跃状态灯**: 绿色脉冲 = 运行中 / 灰色 = 空闲 / 红色 = 错误
- **数据量徽章**: 显示该模块当前处理的数据条数
- **流转箭头**: 模块之间的小箭头，有数据传输时闪烁

---

### 3.6 前端交互规范

#### 3.6.1 通用交互模式

| 场景 | 交互 | 反馈 |
|------|------|------|
| 长时间操作 | 异步任务 + 进度条 | 百分比进度 + 预计剩余时间 |
| 数据加载 | 骨架屏 | 扫描线动画（科技风） |
| 表单提交 | 按钮禁用 + Loading | Toast通知 + 数据刷新 |
| 图表交互 | Hover提示框 + 点击下钻 | 详情弹窗 |
| 迭代过程 | 实时轮询 + 流式更新 | 数字跳动动画 + 状态变更 |
| 错误处理 | 内联错误提示 | 红色边框 + 重试按钮 |

#### 3.6.2 动画规范

```scss
// 扫描线加载效果
@keyframes scan-line {
  0% { background-position: -200% 0; }
  100% { background-position: 200% 0; }
}

// 数字计数动画
@keyframes count-up {
  from { opacity: 0; transform: translateY(10px); }
  to { opacity: 1; transform: translateY(0); }
}

// 进度条流光
@keyframes glow-flow {
  0% { background-position: 0% 50%; }
  100% { background-position: 200% 50%; }
}

// 脉冲状态灯
@keyframes pulse-dot {
  0%, 100% { opacity: 1; transform: scale(1); }
  50% { opacity: 0.5; transform: scale(1.2); }
}
```

---

### 3.7 前端目录结构

```
src/
├── api/                          # API调用层
│   ├── client.ts                 # Axios实例
│   ├── tasks.ts                  # 爬取任务
│   ├── data.ts                   # 数据查询
│   ├── auth.ts                   # 平台登录
│   ├── export.ts                 # 数据导出
│   ├── analysis.ts               # 舆情分析
│   ├── labels.ts                 # 内容标注
│   ├── report.ts                 # 分析报告
│   ├── decision.ts               # 决策生成 (新增)
│   ├── mirofish.ts               # 未来预测 (新增)
│   └── evaluation.ts             # 效果评估 (新增)
├── stores/                       # Pinia状态管理
│   ├── task.ts
│   ├── filter.ts
│   ├── analysis.ts
│   ├── decision.ts               # 决策状态 (新增)
│   ├── simulation.ts             # 模拟状态 (新增)
│   ├── evaluation.ts             # 评估状态 (新增)
│   └── app.ts
├── views/                        # 页面组件
│   ├── Dashboard.vue             # 系统总览
│   ├── FlowVisualization.vue     # 数据流全景 (新增)
│   ├── crawl/                    # 数据获取模块
│   │   ├── LoginManager.vue
│   │   ├── TaskCreate.vue
│   │   ├── TaskMonitor.vue
│   │   ├── DataBrowser.vue
│   │   └── ExportView.vue
│   ├── analysis/                 # 舆情分析模块
│   │   ├── AnalysisOverview.vue
│   │   ├── SentimentView.vue
│   │   ├── LabelView.vue
│   │   └── ReportView.vue
│   ├── decision/                 # 决策生成模块 (新增)
│   │   ├── StrategyRecommend.vue # 策略推荐
│   │   ├── RiskAssessment.vue    # 风险评估详情
│   │   └── IterationHistory.vue  # 迭代历史
│   ├── prediction/               # 未来预测模块 (新增)
│   │   ├── SimulationConfig.vue  # 模拟配置
│   │   ├── SimulationRun.vue     # 模拟运行
│   │   └── PredictionReport.vue  # 预测报告
│   └── evaluation/               # 效果评估模块 (新增)
│       ├── EvaluationOverview.vue # 评估总览
│       ├── TimelineAnalysis.vue  # 事件脉络
│       └── FeedbackTracking.vue  # 迭代反馈
├── components/                   # 通用组件
│   ├── common/
│   │   ├── TechCard.vue
│   │   ├── GlitchText.vue
│   │   ├── PulseDot.vue
│   │   ├── ScanLine.vue
│   │   └── FlowIndicator.vue    # 数据流指示器 (新增)
│   ├── charts/
│   │   ├── SentimentPie.vue
│   │   ├── TrendLine.vue
│   │   ├── PlatformRadar.vue
│   │   ├── WordCloudChart.vue
│   │   ├── RiskRadar.vue        # 风险雷达图 (新增)
│   │   ├── ConvergenceCurve.vue # 收敛曲线 (新增)
│   │   ├── StrategyMatrix.vue   # 策略矩阵 (新增)
│   │   ├── CausalGraph.vue      # 因果关系图 (新增)
│   │   └── TimelineChart.vue    # 事件脉络图 (新增)
│   ├── decision/                 # 决策专用组件 (新增)
│   │   ├── StrategyCard.vue      # 策略卡片
│   │   ├── PriorityMatrix.vue    # 优先级矩阵
│   │   ├── RiskGauge.vue         # 风险仪表盘
│   │   └── ActionTimeline.vue    # 行动时间线
│   ├── prediction/               # 预测专用组件 (新增)
│   │   ├── DualPlatformFeed.vue  # 双平台时间线
│   │   ├── AgentProfileCard.vue  # 代理画像卡
│   │   ├── SimulationControls.vue# 模拟控制面板
│   │   └── PredictionScenarios.vue# 预测情景卡
│   └── evaluation/               # 评估专用组件 (新增)
│       ├── BeforeAfterCompare.vue# 前后对比
│       ├── CausalChainGraph.vue  # 因果链图
│       ├── FeedbackCard.vue      # 反馈卡片
│       └── PhaseIndicator.vue    # 阶段指示器
├── styles/
│   ├── variables.scss
│   ├── theme.scss
│   ├── animations.scss
│   └── grid.scss
├── router/
│   └── index.ts                  # 路由定义（扩展新模块）
└── App.vue
```

---

### 3.8 前端性能优化策略

| 场景 | 策略 | 实现方式 |
|------|------|---------|
| 大量图表渲染 | 懒加载 + 按需渲染 | ECharts `dispose()` + `IntersectionObserver` |
| 实时数据轮询 | 自适应轮询间隔 | 活跃时2s → 空闲时5s → 稳定后10s |
| 图谱数据 | 增量更新 + WebWorker | D3.js数据差异对比，计算移入Worker |
| 长列表渲染 | 虚拟滚动 | `vue-virtual-scroller` 或自定义实现 |
| 组件复用 | `KeepAlive` + 缓存 | 路由级 `<keep-alive :include="cachedViews">` |
| 代码分割 | 路由级懒加载 | `() => import('./views/decision/...')` |
| 图表主题 | 全局注册 | ECharts 主题一次注册，所有图表实例复用 |
| API响应缓存 | Pinia + TTL | 带过期时间的store缓存，避免重复请求 |

---

### 3.9 路由定义

```typescript
// router/index.ts 新增路由
const routes = [
  // ... 现有路由 (dashboard, crawl/*, analysis/*)

  // 决策生成模块
  { path: '/decision/strategies', component: () => import('@/views/decision/StrategyRecommend.vue'), meta: { module: 'decision', accent: '#FF6D00' } },
  { path: '/decision/assessment', component: () => import('@/views/decision/RiskAssessment.vue'), meta: { module: 'decision' } },
  { path: '/decision/iterations', component: () => import('@/views/decision/IterationHistory.vue'), meta: { module: 'decision' } },

  // 未来预测模块
  { path: '/prediction/config', component: () => import('@/views/prediction/SimulationConfig.vue'), meta: { module: 'prediction', accent: '#00E676' } },
  { path: '/prediction/simulation', component: () => import('@/views/prediction/SimulationRun.vue'), meta: { module: 'prediction' } },
  { path: '/prediction/report', component: () => import('@/views/prediction/PredictionReport.vue'), meta: { module: 'prediction' } },

  // 效果评估模块
  { path: '/evaluation/overview', component: () => import('@/views/evaluation/EvaluationOverview.vue'), meta: { module: 'evaluation', accent: '#FFD600' } },
  { path: '/evaluation/timeline', component: () => import('@/views/evaluation/TimelineAnalysis.vue'), meta: { module: 'evaluation' } },
  { path: '/evaluation/feedback', component: () => import('@/views/evaluation/FeedbackTracking.vue'), meta: { module: 'evaluation' } },

  // 全局数据流
  { path: '/flow', component: () => import('@/views/FlowVisualization.vue'), meta: { module: 'system' } },
]
```

---

## 第四部分：实施优先级与阶段划分

### Phase 1：决策生成前端对接（优先级 P0）
- 新建 `api/decision.ts` 对接 Decision Generation Flask API（10个端点）
- 实现 StrategyRecommend.vue / RiskAssessment.vue / IterationHistory.vue
- 验证：从前端完成文件上传 → 风险评估 → 策略生成 → 迭代模拟 全流程

### Phase 2：MiroFish 桥接改造（优先级 P0）
- 重写 `mirofish_bridge.py` 替换随机模拟器为真实 API 调用
- 新建 `bettafish_bridge.py` 使 MiroFish 能接收 BettaFish 报告
- 验证：Decision Gen 策略 → MiroFish 真实模拟 → 预测结果

### Phase 3：预测模块前端（优先级 P1）
- 新建 `api/mirofish.ts` 对接 MiroFish 后端 API（25+端点）
- 实现 SimulationConfig.vue / SimulationRun.vue / PredictionReport.vue
- 验证：从 BettaFish 报告导入 → 图谱构建 → 模拟运行 → 预测报告

### Phase 4：效果评估模块（优先级 P1）
- 新建 `evaluation/` Python 模块
- 新建 `api/evaluation.ts` + 三个 Vue 页面
- 实现前后对比、因果分析、反馈生成
- 验证：评估 → 反馈 → 策略调整闭环

### Phase 5：全局整合与优化（优先级 P2）
- 实现数据流全景图 FlowVisualization.vue
- 全局导航统一、动画优化、性能调优
- 五模块端到端联调测试
