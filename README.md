# 智舆哨兵 Risk Sentinel

基于开源舆情系统 [微舆（BettaFish）](https://github.com/666ghj/BettaFish) 的架构级扩展，实现**谣言/网络暴力/不当言论/隐私泄露**四维风险检测、多智能体交叉验证与全链路闭环管控。

## 系统组成

| 系统 | 端口 | 前端技术 | 说明 |
|------|------|----------|------|
| **智舆哨兵 Risk Sentinel** | 5055 | 原生 JS + ECharts | 2D 风险态势仪表盘，四维检测 + SSE 事件研判 |
| **MAC-POSAIS 3D 态势大屏** | 5124 | Vue3 + Three.js | 3D 舆情穹顶/星云，图谱 + 仿真推演 |

## 快速开始

```bash
# 安装依赖
cd bettafish
pip install -r requirements.txt

# 启动风险检测引擎
python -B -m RiskDetectionEngine.demo_server

# 访问大屏
# http://127.0.0.1:5055/api/risk/dashboard
```

详见 [`docs/后端接入说明.md`](docs/后端接入说明.md)。

## 目录结构

```
up_risk/
├── bettafish/                  # 核心系统（微舆 BettaFish + RiskDetectionEngine）
│   ├── RiskDetectionEngine/    # ★ 自研风险检测引擎（核心创新）
│   ├── QueryEngine/            # 新闻广度搜索 Agent
│   ├── MediaEngine/            # 多模态理解 Agent
│   ├── InsightEngine/          # 私有数据库挖掘 Agent
│   ├── ReportEngine/           # 多轮报告生成 Agent
│   ├── ForumEngine/            # 论坛引擎（Agent 辩论协作）
│   ├── MindSpider/             # 7 平台社交媒体爬虫
│   └── ...
├── docs/                       # 设计文档 / 接入说明 / 模块解构
│   ├── 后端接入说明.md          # ★ 前后端对接权威契约
│   ├── 总体流程概述.md          # ★ 9 阶段全流程设计
│   └── modules/                # 各子模块解构文档
├── frontend-design/            # 前端设计系统规范
└── .gitignore
```

## 核心技术栈

- **后端**: Python 3.9+ / Flask / SQLAlchemy / Celery / Redis
- **AI/ML**: OpenAI 兼容 LLM / RoBERTa / BERT-BiLSTM-CRF / Qwen3 微调
- **爬虫**: Playwright / MindSpider 多平台适配
- **图谱**: Neo4j / Graphiti（POISS 3D）
- **前端**: Vue3 / Three.js / ECharts / 赛博朋克暗色主题

## 文档索引

| 文档 | 内容 |
|------|------|
| [后端接入说明](docs/后端接入说明.md) | API 端点契约、JSON Schema、SSE 格式、踩坑点 |
| [总体流程概述](docs/总体流程概述.md) | 9 阶段全流程闭环设计 |
| [项目综述](docs/project-overview.md) | 目录树、技术栈、端口映射 |
| [前端设计系统](frontend-design/frontend-design-system.md) | 赛博朋克暗色主题、组件、色彩规范 |
| [模块解构](docs/modules/) | 各 Engine 源码级解构 |

## 许可

本项目基于 [GPL-2.0](bettafish/LICENSE) 许可证。BettaFish 版权归原作者所有。
