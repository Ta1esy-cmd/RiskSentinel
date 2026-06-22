# BettaFish 模块化解构规格文档 — 第二批：ForumEngine

## 文档目的

对 BettaFish 系统中的 ForumEngine（论坛模拟引擎）进行模块化解构，产出架构参考和接口文档。

---

## 一、概述

ForumEngine 不是用户直接运行的应用，而是一个**实时日志监控器**。它监视三个分析引擎（Insight/Media/Query）的日志输出，将其中的 SummaryNode 分析摘要提取为"Agent 发言"格式，并周期性调用 LLM "主持人"生成综合分析。所有结果写入共享的 `forum.log` 文件，由 Flask 通过 Socket.IO 实时推送给前端。

### 设计理念

模拟一个"圆桌论坛"：
- 3 个分析引擎化身 3 位"Agent"（Insight Agent、Media Agent、Query Agent）
- LLM 扮演"主持人"（Host），负责综合、质疑、引导讨论
- 用户在前端实时观察多视角分析的碰撞过程

---

## 二、架构

```
ForumEngine/
  ├── monitor.py              → LogMonitor 类（核心监控器）
  ├── llm_host.py             → ForumHost 类（LLM主持人）
  └── __init__.py              → start/stop_forum_monitoring() 导出

外部依赖:
  ├── logs/insight.log        ← InsightEngine 日志
  ├── logs/media.log          ← MediaEngine 日志
  ├── logs/query.log          ← QueryEngine 日志
  └── logs/forum.log          → 输出文件（Socket.IO读取）
```

### 在系统中的位置

```
app.py (Flask主应用)
  │
  ├── start_forum_monitoring()  → 创建 LogMonitor 单例
  │     └── monitor.monitor_logs()  → 守护线程运行
  │
  ├── Socket.IO handler
  │     └── 监听 forum.log 变化 → emit('forum_message') → 前端
  │
  └── /api/forum/log/history   → POST 接口，读取 forum.log 历史内容
      /api/forum/start          → POST 接口，手动启动
      /api/forum/stop           → POST 接口，手动停止
```

---

## 三、核心组件详解

### 3.1 LogMonitor（日志监控器）

**文件：** `ForumEngine/monitor.py`

#### 初始化

```python
class LogMonitor:
    def __init__(self):
        self.is_monitoring = False      # 监控开关
        self.log_files = {
            'insight': 'logs/insight.log',
            'media': 'logs/media.log',
            'query': 'logs/query.log',
        }
        self.file_sizes = {}            # 记录每个日志文件的上次大小
        self.agent_speeches = []        # 累积的Agent发言
        self.speeches_since_last_host = 0  # 距上次Host发言的计数
```

#### 日志检测机制

`monitor_logs()` 在守护线程中运行，**每秒轮询一次**日志文件大小：

```
while self.is_monitoring:
    for engine_name, log_path in self.log_files.items():
        current_size = os.path.getsize(log_path)

        if current_size < self.file_sizes.get(engine_name, 0):
            # 文件缩小 → 引擎重启 → 重置
            self.file_sizes[engine_name] = 0
            self._reset_session()
            continue

        if current_size > self.file_sizes.get(engine_name, 0):
            # 有新内容 → 读取增量
            new_content = self._read_new_content(log_path, self.file_sizes[engine_name])
            self._process_new_content(engine_name, new_content)
            self.file_sizes[engine_name] = current_size

    time.sleep(1)
```

#### 目标行检测

监控器只捕获包含 SummaryNode 模式的行：

```python
SUMMARY_PATTERNS = [
    "FirstSummaryNode",
    "ReflectionSummaryNode",
    "InsightEngine.nodes.summary_node",
    "MediaEngine.nodes.summary_node",
    "QueryEngine.nodes.summary_node",
    "nodes.summary_node",
]
```

#### JSON 提取

当检测到 SummaryNode 输出时，提取 `paragraph_latest_state` 或 `updated_paragraph_latest_state`：

```python
def _extract_summary(self, log_line: str) -> Optional[str]:
    """从日志行提取摘要文本。
    处理多行JSON、ERROR块过滤、JSON修复。
    """
    # 1. 查找 {"paragraph_latest_state": "..."} 或 {"updated_paragraph_latest_state": "..."}
    # 2. 处理转义的换行符 \\n
    # 3. 过滤 [ERROR] 块
    # 4. JSON 解析 + 修复
    # 5. 返回摘要文本字符串
```

#### 会话生命周期

```
状态: IDLE (等待)
  │
  │ 检测到 FirstSummaryNode
  v
状态: ACTIVE (采集中)
  │ 清空 forum.log
  │ 每条 SummaryNode → 写入 forum.log: "[HH:MM:SS] [INSIGHT|MEDIA|QUERY] 摘要文本"
  │ 每累积 5 条 Agent 发言 → 触发 Host 发言
  │
  │ 日志文件缩小 或 7200秒无活动
  v
状态: ENDED
  写入结束标记到 forum.log
  重置内部状态
```

#### Agent 发言累积与触发

```python
def _on_agent_speech(self, engine_name: str, summary: str):
    """当Agent产生新发言时调用。"""
    timestamp = datetime.now().strftime("%H:%M:%S")
    tag = engine_name.upper()  # INSIGHT / MEDIA / QUERY

    # 写入 forum.log
    self._write_to_forum_log(f"[{timestamp}] [{tag}] {summary}")

    # 累积发言
    self.agent_speeches.append({"tag": tag, "content": summary})
    self.speeches_since_last_host += 1

    # 每5条触发一次Host
    if self.speeches_since_last_host >= 5:
        self._trigger_host_speech()

def _trigger_host_speech(self):
    """触发LLM主持人发言。"""
    host = ForumHost()
    recent_speeches = self.agent_speeches[-10:]  # 最近10条发言
    host_content = host.generate_speech(recent_speeches)

    if host_content:
        timestamp = datetime.now().strftime("%H:%M:%S")
        self._write_to_forum_log(f"[{timestamp}] [HOST] {host_content}")
        self.speeches_since_last_host = 0
```

---

### 3.2 ForumHost（LLM主持人）

**文件：** `ForumEngine/llm_host.py`

#### 配置

```python
# 从根 config.py 导入
from config import settings
API_KEY = settings.FORUM_HOST_API_KEY
BASE_URL = settings.FORUM_HOST_BASE_URL
MODEL_NAME = settings.FORUM_HOST_MODEL_NAME
# 默认: qwen-plus via Alibaba DashScope
```

#### 核心方法

```python
class ForumHost:
    def generate_speech(self, recent_speeches: list[dict]) -> Optional[str]:
        """根据最近的Agent发言生成Host综合分析。
        输入: [{"tag": "INSIGHT|MEDIA|QUERY|HOST", "content": str}, ...]
        输出: 综合分析文本 (目标 < 1000字符)
        """
```

#### 主持人角色设定

LLM 系统提示词指示主持人执行以下任务：

1. **事件时间线重构** — 整合各 Agent 时间线信息
2. **跨视角综合** — 对比 Insight（舆情）/ Media（多模态）/ Query（事实核查）的发现
3. **矛盾与错误识别** — 标记不同 Agent 间的信息冲突
4. **趋势预测与风险识别** — 基于综合信息判断走向
5. **后续讨论引导** — 提出 2-3 个后续问题引导讨论

#### 输出结构

每次 Host 发言的格式：
```
事件总结 → 观点比较 → 深度分析 → 讨论引导
```

目标长度 < 1000 字符，保持简洁有力。

---

## 四、数据流

```
InsightEngine 写日志 → logs/insight.log
                              │
MediaEngine 写日志   → logs/media.log
                              │     ↘
QueryEngine 写日志   → logs/query.log
                              │     ↘
                              v       v
                    LogMonitor (每秒轮询)
                         │
                         │ 检测到 SummaryNode 模式
                         v
                    提取 paragraph_latest_state
                         │
                         v
                    格式化为 "[HH:MM:SS] [TAG] 摘要"
                         │
                         ├──> 写入 logs/forum.log
                         │         │
                         │         v
                         │    app.py Socket.IO
                         │         │
                         │         v
                         │    前端论坛UI (实时显示)
                         │
                         ├──> 累积到 agent_speeches[]
                         │
                         │ 每5条Agent发言
                         v
                    ForumHost.generate_speech()
                         │
                         v
                    LLM (qwen-plus) 生成综合分析
                         │
                         v
                    写入 logs/forum.log: "[HH:MM:SS] [HOST] 分析"
```

---

## 五、与外部组件的交互

### 5.1 输入依赖

| 来源 | 文件 | 格式 | 说明 |
|------|------|------|------|
| InsightEngine | `logs/insight.log` | 纯文本日志 | 监视 SummaryNode 输出行 |
| MediaEngine | `logs/media.log` | 纯文本日志 | 同上 |
| QueryEngine | `logs/query.log` | 纯文本日志 | 同上 |

ForumEngine **不直接调用**任何引擎的 API，完全通过文件系统间接通信。

### 5.2 输出

| 输出 | 格式 | 消费者 |
|------|------|--------|
| `logs/forum.log` | `[HH:MM:SS] [SOURCE] content` | app.py → Socket.IO → 前端 |

**无数据库交互**——ForumEngine 严格基于文件。

### 5.3 反向依赖

MediaEngine 和 QueryEngine 的 SummaryNode 中包含 `forum_reader` 集成——它们可以**读取** Host 的发言并融入自己的分析中：

```python
# MediaEngine/QueryEngine 的 FirstSummaryNode / ReflectionSummaryNode 中:
try:
    from utils.forum_reader import get_latest_host_speech, format_host_speech_for_prompt
    host_speech = get_latest_host_speech()
    if host_speech:
        message = format_host_speech_for_prompt(host_speech) + message
except ImportError:
    pass
```

这形成了一个**反馈循环**：
```
Engine输出 → ForumEngine监控 → Host综合 → forum.log
                ↑                                    │
                └── Engine读取Host发言 ←─────────────┘
```

---

## 六、启动与停止

### 由 Flask 主应用管理

```python
# 启动
def start_forum_monitoring():
    """创建 LogMonitor 单例，启动守护线程。"""
    global _monitor
    _monitor = LogMonitor()
    thread = threading.Thread(target=_monitor.monitor_logs, daemon=True)
    thread.start()

# 停止
def stop_forum_monitoring():
    """设置 is_monitoring=False，等待线程结束（最多2秒）。"""
    _monitor.is_monitoring = False
    _monitor.thread.join(timeout=2)
    # 写入结束标记到 forum.log
```

### 触发时机

1. **系统初始化** — `initialize_system_components()` 中自动启动
2. **前端按钮** — `/api/forum/start` 和 `/api/forum/stop` 手动控制
3. **系统关闭** — `cleanup_processes()` 中自动停止

---

## 七、关键接口定义

### LogMonitor

```python
class LogMonitor:
    def monitor_logs(self) -> None:
        """主循环：每秒轮询日志文件，检测SummaryNode输出。
        守护线程运行，通过 is_monitoring 标志控制停止。
        """

    def _process_new_content(self, engine_name: str, content: str) -> None:
        """处理日志增量内容。提取SummaryNode行，解析JSON，
        格式化后写入forum.log并累积计数。"""

    def _extract_summary(self, log_line: str) -> Optional[str]:
        """从日志行提取摘要文本。
        处理: 多行JSON、ERROR块过滤、转义字符、JSON修复。
        返回: 摘要字符串 或 None
        """

    def _trigger_host_speech(self) -> None:
        """累积5条Agent发言后触发Host LLM生成综合分析。"""
```

### ForumHost

```python
class ForumHost:
    def generate_speech(self, recent_speeches: list[dict]) -> Optional[str]:
        """LLM主持人综合分析。
        输入: [{"tag": "INSIGHT|MEDIA|QUERY|HOST", "content": str}, ...]
        输出: 综合分析文本 (< 1000字符) 或 None(失败时)
        LLM: ForumHost专用配置 (默认 qwen-plus via DashScope)
        """
```

### Flask API

```python
POST /api/forum/start    → 手动启动论坛监控
POST /api/forum/stop     → 手动停止论坛监控
POST /api/forum/log/history  → 获取forum.log历史内容
    请求: {"position": 0, "max_lines": 5000}
    返回: {"lines": ["[HH:MM:SS] [SOURCE] content", ...], "total_lines": int}
```

---

## 八、外部依赖

| 依赖 | 用途 | 配置项 |
|------|------|--------|
| OpenAI 兼容 LLM | Host 主持人生成 | `FORUM_HOST_API_KEY/BASE_URL/MODEL_NAME` |
| 文件系统 | 日志读写 | `logs/` 目录 |
| Socket.IO | 实时推送到前端 | Flask-SocketIO |

---

## 九、可复用边界

| 组件 | 独立性 | 复用场景 |
|------|--------|---------|
| **LogMonitor 日志监控模式** | 高 | 任何需要从多个日志源提取结构化信息的场景 |
| **ForumHost LLM主持人** | 完全独立 | 任何需要多视角信息综合的场景 |
| **轮询+触发模式** | 可提取 | "累积N条输入后触发处理"的通用模式 |
| **forum.log 格式** | 可参考 | 轻量级进程间通信（文件+Socket.IO） |

### 复用注意事项

1. **文件轮询有延迟**：每秒轮询一次，对于实时性要求高的场景可改用 inotify/watchdog
2. **无持久化**：所有输出只在 `forum.log`，重启后丢失。需要历史数据时应增加数据库存储
3. **硬编码参数**：触发间隔（5条）、超时（7200秒）等为硬编码，复用时建议参数化
4. **线程模型**：使用守护线程，主进程退出时自动终止。需要更健壮的进程管理时可改用独立进程
5. **反馈循环**：Engine → Forum → Host → forum.log → Engine 的循环设计可应用于任何多Agent协同分析场景
