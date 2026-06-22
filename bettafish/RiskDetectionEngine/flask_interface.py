import asyncio
import json
import logging
import pathlib
import threading
import uuid
from datetime import datetime

from flask import Blueprint, request, jsonify, render_template, send_from_directory, Response, stream_with_context

import jinja2 as _jinja2

from RiskDetectionEngine.masking import mask_payload as _mask_sensitive_payload

logger = logging.getLogger(__name__)

risk_bp = Blueprint('risk_detection', __name__, url_prefix='/api/risk')

_STATIC_DIR = pathlib.Path(__file__).resolve().parent / "static"
_TEMPLATE_DIR = pathlib.Path(__file__).resolve().parent / "templates"


@risk_bp.route('/page')
def risk_page():
    """智舆哨兵前端页面"""
    from flask import current_app
    # 临时将模板目录加入 Jinja 搜索路径
    jinja_loader = current_app.jinja_loader
    current_app.jinja_loader = _jinja_chained_loader(jinja_loader)
    try:
        return render_template('risk_detection.html')
    finally:
        current_app.jinja_loader = jinja_loader


@risk_bp.route('/dashboard')
def risk_dashboard():
    """智舆哨兵风险态势大屏入口（与 /page 同页，语义化别名）"""
    return risk_page()


@risk_bp.route('/static/<path:filename>')
def risk_static(filename):
    return send_from_directory(_STATIC_DIR, filename)


class _jinja_chained_loader:
    """Chain two Jinja template loaders."""

    def __init__(self, fallback):
        self._primary = _jinja2.FileSystemLoader(str(_TEMPLATE_DIR))
        self._fallback = fallback

    def get_source(self, environment, template):
        try:
            return self._primary.get_source(environment, template)
        except _jinja2.TemplateNotFound:
            return self._fallback.get_source(environment, template)

    def list_templates(self):
        return self._primary.list_templates() + self._fallback.list_templates()


_agent = None
_agent_mode = "uninitialized"
_memory_tasks = {}
_memory_results = {}
_memory_decisions = {}
_review_updates = {}
_disposal_updates = {}

# ReportEngine 单例（深度报告用，复用其 deepseek 配置）
_report_agent = None
_report_agent_lock = threading.Lock()


def _get_report_agent():
    """lazy 初始化 ReportEngine 的 ReportAgent 单例。

    首次调用 create_agent()（读 ReportEngine 自带 .env / deepseek 配置）。
    缺依赖时抛异常，由调用方捕获返回 503 降级，不影响 risk 主流程。
    """
    global _report_agent
    if _report_agent is None:
        with _report_agent_lock:
            if _report_agent is None:
                from ReportEngine.agent import create_agent
                _report_agent = create_agent()
    return _report_agent

# ── 共享 event loop，避免 asyncpg 连接跨 loop 复用报错 ──
_loop = None
_loop_thread = None


def _get_loop() -> asyncio.AbstractEventLoop:
    global _loop, _loop_thread
    if _loop is None or _loop.is_closed():
        _loop = asyncio.new_event_loop()

        def _run():
            asyncio.set_event_loop(_loop)
            _loop.run_forever()

        _loop_thread = threading.Thread(target=_run, daemon=True)
        _loop_thread.start()
    return _loop


def _run_async(coro):
    loop = _get_loop()
    future = asyncio.run_coroutine_threadsafe(coro, loop)
    return future.result(timeout=30)


def _split_sql_statements(sql: str) -> list:
    """按真正的语句边界（分号）切分 SQL，正确跳过字符串字面量、
    行注释（-- ...）和块注释（/* ... */）内部的分号。

    替代粗暴的 sql.split(";")，避免破坏含分号字面量的 DDL（如
    DEFAULT 'pending;'、含分号的 JSON 默认值、注释里的分号等）。
    """
    statements = []
    buf = []
    i = 0
    n = len(sql)
    quote = None  # 当前字符串引号字符（' 或 "），None 表示不在字符串内
    while i < n:
        ch = sql[i]
        nxt = sql[i + 1] if i + 1 < n else ""

        # 处于字符串字面量内：只关心引号闭合（双写引号 = 转义）
        if quote is not None:
            buf.append(ch)
            if ch == quote:
                if nxt == quote:  # 转义的双引号 ''
                    buf.append(nxt)
                    i += 2
                    continue
                quote = None
            i += 1
            continue

        # 非字符串状态
        if ch in ("'", '"'):
            quote = ch
            buf.append(ch)
            i += 1
            continue
        # 行注释 --：直到行尾的分号不算语句边界
        if ch == "-" and nxt == "-":
            end = sql.find("\n", i)
            if end == -1:
                buf.append(sql[i:])
                i = n
            else:
                buf.append(sql[i:end])
                i = end
            continue
        # 块注释 /* ... */：内部分号不算
        if ch == "/" and nxt == "*":
            end = sql.find("*/", i + 2)
            if end == -1:
                buf.append(sql[i:])
                i = n
            else:
                buf.append(sql[i:end + 2])
                i = end + 2
            continue
        # 真正的语句分隔符
        if ch == ";":
            statements.append("".join(buf))
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1

    if buf:
        tail = "".join(buf).strip()
        if tail:
            statements.append(tail)
    return statements


# ── 初始化 ──


def initialize_risk_engine():
    global _agent, _agent_mode
    try:
        from .agent import RiskDetectionAgent
        _agent = RiskDetectionAgent()
        _agent_mode = "full"
        logger.info("RiskDetectionEngine 初始化成功: full mode")
    except Exception as e:
        _agent = None
        _agent_mode = "local"
        logger.warning(
            "RiskDetectionEngine 正式模式初始化失败，已切换本地规则演示模式: %s",
            e,
            exc_info=True,
        )


@risk_bp.route('/init', methods=['POST'])
def init_engine():
    if _agent or _agent_mode == "local":
        return jsonify({
            "code": 200,
            "message": f"RiskDetectionEngine 已初始化（{_agent_mode} mode）",
            "data": {"mode": _agent_mode},
        })
    try:
        initialize_risk_engine()
        return jsonify({
            "code": 200,
            "message": f"RiskDetectionEngine 初始化成功（{_agent_mode} mode）",
            "data": {"mode": _agent_mode},
        })
    except Exception as e:
        logger.error("[RiskAPI] 初始化失败: %s", e, exc_info=True)
        return jsonify({"code": 500, "message": f"初始化失败: {e}"}), 500


@risk_bp.route('/init-schema', methods=['POST'])
def init_schema():
    import pathlib
    from sqlalchemy import text
    from InsightEngine.utils.db import get_async_engine

    schema_path = pathlib.Path(__file__).parent / "db" / "schema.sql"
    sql = schema_path.read_text(encoding="utf-8")

    async def run_sql():
        engine = get_async_engine()
        async with engine.connect() as conn:
            # 按真正的语句边界切分，跳过单/双引号字符串、行注释、块注释内的分号。
            # 旧实现 sql.split(";") 会破坏含分号字面量（如 DEFAULT 'a;b'、
            # 行内 -- 注释里的分号）的 SQL，导致建表失败或部分建表。
            for stmt in _split_sql_statements(sql):
                stmt = stmt.strip()
                if stmt:
                    await conn.execute(text(stmt))
            await conn.commit()

    try:
        _run_async(run_sql())
        return jsonify({"code": 200, "message": "数据库表创建成功"})
    except Exception as e:
        return jsonify({"code": 500, "message": str(e)})


# ── 分析 ──


@risk_bp.route('/analyze', methods=['POST'])
def start_analysis():
    data = request.get_json(silent=True) or {}
    topic = data.get('topic', '')
    max_items = data.get('max_items', 50)
    include_comments = data.get('include_comments', True)

    if not topic:
        return jsonify({"code": 400, "message": "缺少 topic 参数"}), 400
    if _agent_mode == "local":
        try:
            task_id = _run_local_analysis(topic)
            return jsonify({
                "code": 200,
                "message": "分析任务已完成（local mode）",
                "data": {"topic": topic, "task_id": task_id, "mode": "local"},
            })
        except Exception as e:
            logger.error("[RiskAPI] 本地模式分析失败: %s", e, exc_info=True)
            return jsonify({"code": 500, "message": str(e)}), 500

    if not _agent:
        return jsonify({"code": 503, "message": "RiskDetectionEngine 未初始化"}), 503

    loop = _get_loop()

    def run():
        asyncio.run_coroutine_threadsafe(
            _agent.analyze_topic(topic, max_items, include_comments), loop
        )

    threading.Thread(target=run, daemon=True).start()
    return jsonify({"code": 200, "message": "分析任务已启动", "data": {"topic": topic}})


def _run_local_analysis(topic: str) -> str:
    from .demo_agent import analyze_single_text

    task_id = str(uuid.uuid4())[:8]
    text = _local_topic_to_sample(topic)
    detection = _run_async(analyze_single_text(text=text, platform="manual"))
    result = detection["results"][0]
    decision = detection["decision"]
    task = {
        "task_id": task_id,
        "topic": topic,
        "status": "completed",
        "total_items": 1,
        "processed_items": 1,
        "risk_level": decision.get("risk_level"),
        "risk_level_cn": decision.get("risk_level_cn"),
        "risk_color": decision.get("risk_color"),
        "rule_matched": decision.get("rule_matched"),
        "report_triggered": decision.get("trigger_report"),
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "mode": "local",
    }
    result["task_id"] = task_id
    _memory_tasks[task_id] = task
    _memory_results[task_id] = [result]
    _memory_decisions[task_id] = decision
    return task_id


def _local_topic_to_sample(topic: str) -> str:
    text = (topic or "").strip()
    if len(text) >= 20:
        return text
    return (
        f"网传{text or '某事件'}存在重大风险，官方隐瞒，大家转发曝光，"
        "评论区出现攻击和围攻动员，请系统进行风险研判。"
    )


@risk_bp.route('/demo-analyze', methods=['POST'])
def demo_analyze_text():
    """Run a single-text local risk analysis without DB or LLM dependencies."""
    data = request.get_json(silent=True) or {}
    text = (data.get("text") or "").strip()
    platform = (data.get("platform") or "manual").strip()

    if not text:
        return jsonify({"code": 400, "message": "缺少 text 参数"}), 400
    if len(text) > 5000:
        return jsonify({"code": 400, "message": "文本过长，单条演示检测最多支持5000字"}), 400

    try:
        from .demo_agent import analyze_single_text
        result = _run_async(analyze_single_text(text=text, platform=platform))
        return jsonify({"code": 200, "data": result})
    except Exception as e:
        logger.error("[RiskAPI] 单条演示检测失败: %s", e, exc_info=True)
        return jsonify({"code": 500, "message": str(e)}), 500


@risk_bp.route('/event-report', methods=['POST'])
def event_report():
    """Generate an event evolution and people intelligence report."""
    data = request.get_json(silent=True) or {}
    text = (data.get("text") or "").strip()
    topic = (data.get("topic") or "单条样本").strip()

    if not text:
        return jsonify({"code": 400, "message": "缺少 text 参数"}), 400
    if len(text) > 5000:
        return jsonify({"code": 400, "message": "文本过长，最多支持5000字"}), 400

    try:
        from .demo_agent import analyze_single_text
        from .event_report_agent import build_event_report

        detection = _run_async(analyze_single_text(text=text, platform="manual"))
        risk_result = (detection.get("results") or [{}])[0]
        report = build_event_report(text=text, risk_result=risk_result, topic=topic)
        payload = _mask_sensitive_payload({"detection": detection, "report": report})
        return jsonify({"code": 200, "data": payload})
    except Exception as e:
        logger.error("[RiskAPI] 事件研判报告生成失败: %s", e, exc_info=True)
        return jsonify({"code": 500, "message": str(e)}), 500


@risk_bp.route('/event-report/stream', methods=['POST'])
def event_report_stream():
    """Stream event report generation progress as Server-Sent Events."""
    data = request.get_json(silent=True) or {}
    text = (data.get("text") or "").strip()
    topic = (data.get("topic") or "单条样本").strip()

    if not text:
        return jsonify({"code": 400, "message": "缺少 text 参数"}), 400
    if len(text) > 5000:
        return jsonify({"code": 400, "message": "文本过长，最多支持5000字"}), 400

    def _event(payload: dict) -> str:
        return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"

    # 心跳：每隔 HEARTBEAT_INTERVAL 秒插入一次 heartbeat，防止代理/负载均衡器
    # 因长时间无数据而断开 SSE 连接（典型超时 30-60s）。
    import queue as _queue
    HEARTBEAT_INTERVAL = 25

    def _heartbeat_loop(stop: threading.Event, evq: _queue.Queue):
        while not stop.wait(HEARTBEAT_INTERVAL):
            evq.put("heartbeat")

    @stream_with_context
    def _generate():
        stop = threading.Event()
        evq = _queue.Queue()
        heartbeat_thread = threading.Thread(
            target=_heartbeat_loop, args=(stop, evq), daemon=True)
        heartbeat_thread.start()
        try:
            from .demo_agent import analyze_single_text
            from .event_report_agent import stream_event_report

            yield _event({
                "type": "agent_step",
                "data": {
                    "agent": "RiskDetectionAgent",
                    "round": 0,
                    "stage": "四维风险检测",
                    "message": "调用谣言、网暴、不当言论、隐私泄露检测引擎，生成基础风险证据。",
                },
            })
            detection = _run_async(analyze_single_text(text=text, platform="manual"))
            risk_result = (detection.get("results") or [{}])[0]
            yield _event({"type": "detection", "data": _mask_sensitive_payload(detection)})

            for payload in stream_event_report(text=text, risk_result=risk_result, topic=topic):
                yield _event(_mask_sensitive_payload(payload))
                # 每产出一个事件后清空积压的心跳（避免在密集输出中塞入多余 heartbeat）
                while not evq.empty():
                    try:
                        evq.get_nowait()
                    except _queue.Empty:
                        break
        except Exception as e:
            logger.error("[RiskAPI] 流式事件报告失败: %s", e, exc_info=True)
            yield _event({"type": "error", "message": str(e)})
        finally:
            stop.set()
            # 排空心跳队列，避免残留 heartbeat 在下次请求中误发
            while not evq.empty():
                try:
                    evq.get_nowait()
                except _queue.Empty:
                    break

    return Response(_generate(), mimetype="text/event-stream")


@risk_bp.route('/report-from-task/stream', methods=['POST'])
def report_from_task_stream():
    """基于当前分析任务的真实检测结果，用 LLM 生成结构化长文研判报告（SSE）。

    与 /event-report/stream 不同：本端点不要求手动粘贴文本，而是直接读取指定
    task_id 已入库的检测结果（四维评分/高风险条目/决策），交给 LLM 生成贴合
    舆情检测语义的长文报告。
    """
    data = request.get_json(silent=True) or {}
    task_id = (data.get("task_id") or "").strip()
    if not task_id:
        return jsonify({"code": 400, "message": "缺少 task_id 参数"}), 400
    if _agent_mode != "full" or not _agent:
        return jsonify({"code": 503, "message": "检测引擎未初始化或处于 local 模式，无法生成 LLM 报告"}), 503

    def _event(payload: dict) -> str:
        return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"

    @stream_with_context
    def _generate():
        try:
            from InsightEngine.utils.db import fetch_all
            from .event_report_agent import build_llm_event_report

            yield _event({"type": "stage", "data": {"message": "正在读取该任务的检测结果", "stage": "load_data"}})

            async def _fetch():
                task_rows = await fetch_all(
                    "SELECT * FROM risk_detection_tasks WHERE task_id = :tid", {"tid": task_id})
                result_rows = await fetch_all(
                    "SELECT * FROM risk_detection_results WHERE task_id = :tid "
                    "ORDER BY overall_harmfulness DESC", {"tid": task_id})
                decision_rows = await fetch_all(
                    "SELECT * FROM risk_decisions WHERE task_id = :tid", {"tid": task_id})
                return task_rows, result_rows, decision_rows

            task_rows, result_rows, decision_rows = _run_async(_fetch())
            results = [dict(r) for r in result_rows]
            decision = dict(decision_rows[0]) if decision_rows else {}
            topic = (dict(task_rows[0]).get("topic") if task_rows else "") or ""

            if not results:
                yield _event({"type": "error", "data": {"message": "该任务暂无检测结果，请先完成检测分析"}})
                yield _event({"type": "done", "data": {"message": "结束"}})
                return

            # 脱敏后喂给 LLM（content_text 入库时已 mask_text，此处再兜底递归脱敏）
            safe_results = _mask_sensitive_payload(results)
            safe_decision = _mask_sensitive_payload(decision)

            yield _event({"type": "stage", "data": {"message": "LLM 正在生成研判报告（约需 30-60 秒，请稍候）", "stage": "llm_writing"}})

            # _run_async 固定 30s 超时不够 LLM 长文生成，这里直接用 600s
            loop = _get_loop()
            future = asyncio.run_coroutine_threadsafe(
                build_llm_event_report(topic, safe_results, safe_decision, _agent.llm), loop)
            report = future.result(timeout=600)

            yield _event({"type": "report", "data": report})
            yield _event({"type": "done", "data": {"message": "报告生成完成"}})
        except Exception as e:
            logger.error("[RiskAPI] 基于任务的报告生成失败: %s", e, exc_info=True)
            yield _event({"type": "error", "data": {"message": f"报告生成失败: {e}"}})

    return Response(_generate(), mimetype="text/event-stream")


@risk_bp.route('/deep-report/stream', methods=['POST'])
def deep_report_stream():
    """接入 ReportEngine 生成万字级深度事件研判报告（SSE）。

    流程：拉 task 检测结果 → 组装深度素材（report_material）→ 后台线程调
    ReportAgent.generate_report(custom_template=DEEP_REPORT_TEMPLATE) → 通过 queue
    转发其流式事件为 SSE → 完成后内联返回 HTML。generate_report 是同步长任务
    （3-8 分钟），必须放后台线程避免阻塞 SSE。
    """
    import queue as _queue
    data = request.get_json(silent=True) or {}
    task_id = (data.get("task_id") or "").strip()
    if not task_id:
        return jsonify({"code": 400, "message": "缺少 task_id 参数"}), 400
    if _agent_mode != "full" or not _agent:
        return jsonify({"code": 503, "message": "检测引擎未初始化（需 full 模式）"}), 503

    def _event(payload: dict) -> str:
        return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"

    @stream_with_context
    def _generate():
        try:
            from InsightEngine.utils.db import fetch_all
            from .report_material import build_deep_report_material, DEEP_REPORT_TEMPLATE

            yield _event({"type": "stage", "data": {"stage": "load_data", "message": "正在读取检测结果与采集内容"}})

            async def _fetch():
                task_rows = await fetch_all(
                    "SELECT * FROM risk_detection_tasks WHERE task_id = :tid", {"tid": task_id})
                result_rows = await fetch_all(
                    "SELECT * FROM risk_detection_results WHERE task_id = :tid "
                    "ORDER BY overall_harmfulness DESC", {"tid": task_id})
                decision_rows = await fetch_all(
                    "SELECT * FROM risk_decisions WHERE task_id = :tid", {"tid": task_id})
                return task_rows, result_rows, decision_rows

            task_rows, result_rows, decision_rows = _run_async(_fetch())
            results = [dict(r) for r in result_rows]
            decision = dict(decision_rows[0]) if decision_rows else {}
            topic = (dict(task_rows[0]).get("topic") if task_rows else "") or ""

            if not results:
                yield _event({"type": "error", "data": {"message": "该任务暂无检测结果，请先完成检测分析"}})
                yield _event({"type": "done", "data": {"message": "结束"}})
                return

            safe_results = _mask_sensitive_payload(results)
            safe_decision = _mask_sensitive_payload(decision)

            yield _event({"type": "stage", "data": {"stage": "material", "message": "正在组装深度报告素材"}})
            material = _run_async(build_deep_report_material(topic, safe_results, safe_decision))
            yield _event({"type": "stage", "data": {"stage": "material_ready",
                          "message": f"素材组装完成（{len(material)} 字），启动 ReportEngine 生成万字报告（约 3-8 分钟）"}})

            try:
                agent = _get_report_agent()
            except Exception as e:
                yield _event({"type": "error", "data": {"message": f"ReportEngine 初始化失败: {e}"}})
                yield _event({"type": "done", "data": {"message": "结束"}})
                return

            template = DEEP_REPORT_TEMPLATE.replace("{topic}", topic or "舆情事件")
            evq: _queue.Queue = _queue.Queue()

            def _runner():
                try:
                    out = agent.generate_report(
                        query=topic or "舆情事件深度研判",
                        reports=[material],
                        custom_template=template,
                        forum_logs="",
                        save_report=True,
                        stream_handler=lambda et, pl: evq.put(("evt", et, pl)),
                    )
                    # 从 Document IR 渲染高质量 Markdown（保留表格/加粗/列表结构，
                    # 远优于 HTML 反向 strip）。失败时返回空串，前端降级 strip。
                    md_content = ""
                    try:
                        import os  # _runner 局部需 os.path（flask_interface 模块级未导入）
                        # 优先用 generate_report 返回的 ir_filepath；拿不到则 glob 最新 ir 兜底
                        ir_path = out.get("ir_filepath") if isinstance(out, dict) else None
                        if not ir_path or not os.path.exists(ir_path):
                            import glob as _glob
                            cands = sorted(
                                _glob.glob("final_reports/ir/*.json"),
                                key=os.path.getmtime, reverse=True,
                            )
                            if cands:
                                ir_path = cands[0]
                                logger.info("[RiskAPI] ir_filepath 未从返回值获取，兜底使用最新 ir: %s", ir_path)
                        if ir_path and os.path.exists(ir_path):
                            import json as _json
                            with open(ir_path, encoding="utf-8") as f:
                                doc_ir = _json.load(f)
                            from ReportEngine.renderers import MarkdownRenderer
                            md_content = MarkdownRenderer().render(doc_ir, ir_file_path=ir_path) or ""
                            logger.info("[RiskAPI] Markdown 渲染成功: %d 字", len(md_content))
                        else:
                            logger.warning("[RiskAPI] 未找到 ir 文件，MD 下载将降级 HTML strip")
                    except Exception as me:  # noqa: BLE001
                        logger.warning("[RiskAPI] Markdown 渲染失败，MD 下载将降级 HTML strip: %s", me)
                    evq.put(("done", out, md_content))
                except Exception as e:  # noqa: BLE001
                    evq.put(("err", None, str(e)))

            threading.Thread(target=_runner, daemon=True).start()

            while True:
                kind, a, b = evq.get()
                if kind == "evt":
                    yield _event({"type": "report_engine", "event": a, "data": b})
                elif kind == "done":
                    out, md_content = a, (b or "")
                    html = out.get("html_content", "") if isinstance(out, dict) else (out or "")
                    yield _event({"type": "html_ready",
                                  "data": {"html": html, "md": md_content, "task_id": task_id}})
                    yield _event({"type": "done", "data": {"message": "深度研判报告生成完成"}})
                    break
                elif kind == "err":
                    yield _event({"type": "error", "data": {"message": f"报告生成失败: {b}"}})
                    yield _event({"type": "done", "data": {"message": "结束"}})
                    break
        except Exception as e:
            logger.error("[RiskAPI] 深度报告生成失败: %s", e, exc_info=True)
            yield _event({"type": "error", "data": {"message": f"深度报告生成失败: {e}"}})

    return Response(_generate(), mimetype="text/event-stream")


@risk_bp.route('/governance-package', methods=['POST'])
def governance_package():
    """Build propagation, coordination, KG, review and disposal views."""
    data = request.get_json(silent=True) or {}
    text = (data.get("text") or "").strip()
    topic = (data.get("topic") or "复合型网络舆情事件").strip()
    detection = data.get("detection") or {}
    event_report_data = data.get("event_report") or {}

    if not text:
        return jsonify({"code": 400, "message": "缺少 text 参数"}), 400
    if len(text) > 5000:
        return jsonify({"code": 400, "message": "文本过长，最多支持5000字"}), 400

    try:
        from .demo_agent import analyze_single_text
        from .event_report_agent import build_event_report
        from .governance_agent import build_governance_package

        if not detection:
            detection = _run_async(analyze_single_text(text=text, platform="manual"))
        risk_result = (detection.get("results") or [{}])[0]
        if not event_report_data:
            event_report_data = build_event_report(text=text, risk_result=risk_result, topic=topic)
        package = build_governance_package(
            text=text,
            detection=detection,
            event_report=event_report_data,
            topic=topic,
        )
        return jsonify({"code": 200, "data": _mask_sensitive_payload(package)})
    except Exception as e:
        logger.error("[RiskAPI] 治理增强包生成失败: %s", e, exc_info=True)
        return jsonify({"code": 500, "message": str(e)}), 500


@risk_bp.route('/governance-package/stream', methods=['POST'])
def governance_package_stream():
    """Stream governance package generation as Server-Sent Events."""
    data = request.get_json(silent=True) or {}
    text = (data.get("text") or "").strip()
    topic = (data.get("topic") or "复合型网络舆情事件").strip()
    detection = data.get("detection") or {}
    event_report_data = data.get("event_report") or {}

    if not text:
        return jsonify({"code": 400, "message": "缺少 text 参数"}), 400
    if len(text) > 5000:
        return jsonify({"code": 400, "message": "文本过长，最多支持5000字"}), 400

    def _event(payload: dict) -> str:
        return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"

    # 心跳防代理超时（同 event-report/stream）
    import queue as _queue
    HEARTBEAT_INTERVAL = 25

    def _heartbeat_loop(stop: threading.Event, evq: _queue.Queue):
        while not stop.wait(HEARTBEAT_INTERVAL):
            evq.put("heartbeat")

    @stream_with_context
    def _generate():
        stop = threading.Event()
        evq = _queue.Queue()
        heartbeat_thread = threading.Thread(
            target=_heartbeat_loop, args=(stop, evq), daemon=True)
        heartbeat_thread.start()
        try:
            from .demo_agent import analyze_single_text
            from .event_report_agent import build_event_report
            from .governance_agent import stream_governance_package

            if not detection:
                yield _event({
                    "type": "agent_step",
                    "data": {
                        "agent": "RiskDetectionAgent",
                        "round": 5,
                        "stage": "治理前置检测",
                        "message": "补齐治理增强包所需的风险标签、证据片段和置信度。",
                    },
                })
                local_detection = _run_async(analyze_single_text(text=text, platform="manual"))
            else:
                local_detection = detection
            risk_result = (local_detection.get("results") or [{}])[0]
            local_event_report = event_report_data or build_event_report(
                text=text,
                risk_result=risk_result,
                topic=topic,
            )
            for payload in stream_governance_package(
                text=text,
                detection=local_detection,
                event_report=local_event_report,
                topic=topic,
            ):
                yield _event(_mask_sensitive_payload(payload))
                # 清空积压心跳
                while not evq.empty():
                    try:
                        evq.get_nowait()
                    except _queue.Empty:
                        break
        except Exception as e:
            logger.error("[RiskAPI] 流式治理增强包失败: %s", e, exc_info=True)
            yield _event({"type": "error", "message": str(e)})
        finally:
            stop.set()
            while not evq.empty():
                try:
                    evq.get_nowait()
                except _queue.Empty:
                    break

    return Response(_generate(), mimetype="text/event-stream")


@risk_bp.route('/review/update', methods=['POST'])
def update_review_item():
    data = request.get_json(silent=True) or {}
    item_id = data.get("id")
    status = data.get("status")

    if not item_id or not status:
        return jsonify({"code": 400, "message": "缺少 id 或 status 参数"}), 400

    # 合法复核状态枚举（与接入说明 A2 节对齐）
    _VALID_REVIEW_STATUS = {
        "pending", "in_review", "reviewed", "confirmed",
        "escalated", "dismissed", "needs_followup",
    }
    if status not in _VALID_REVIEW_STATUS:
        return jsonify({
            "code": 400,
            "message": f"非法 status: {status}，允许值: {', '.join(sorted(_VALID_REVIEW_STATUS))}",
        }), 400

    _review_updates[item_id] = {
        "id": item_id,
        "status": status,
        "operator": data.get("operator") or "demo-reviewer",
        "note": data.get("note") or "",
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    return jsonify({"code": 200, "data": _review_updates[item_id]})


@risk_bp.route('/disposal/update', methods=['POST'])
def update_disposal_item():
    data = request.get_json(silent=True) or {}
    item_id = data.get("id")
    status = data.get("status")

    if not item_id or not status:
        return jsonify({"code": 400, "message": "缺少 id 或 status 参数"}), 400

    # 合法处置状态枚举（与接入说明 A2 节对齐）
    _VALID_DISPOSAL_STATUS = {
        "pending", "processing", "resolved", "closed",
        "transferred", "escalated", "reopened",
    }
    if status not in _VALID_DISPOSAL_STATUS:
        return jsonify({
            "code": 400,
            "message": f"非法 status: {status}，允许值: {', '.join(sorted(_VALID_DISPOSAL_STATUS))}",
        }), 400

    _disposal_updates[item_id] = {
        "id": item_id,
        "status": status,
        "operator": data.get("operator") or "demo-handler",
        "note": data.get("note") or "",
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    return jsonify({"code": 200, "data": _disposal_updates[item_id]})


@risk_bp.route('/export-report', methods=['POST'])
def export_report():
    data = request.get_json(silent=True) or {}
    fmt = (data.get("format") or "docx").lower()
    text = (data.get("text") or "").strip()
    topic = (data.get("topic") or "舆情风险治理报告").strip()
    detection = data.get("detection") or {}
    event_report_data = data.get("event_report") or {}
    governance_data = data.get("governance_package") or {}

    if fmt not in {"docx", "pdf"}:
        return jsonify({"code": 400, "message": "仅支持 docx 或 pdf"}), 400

    try:
        from .demo_agent import analyze_single_text
        from .event_report_agent import build_event_report
        from .governance_agent import build_governance_package, export_governance_report

        if text and not detection:
            detection = _run_async(analyze_single_text(text=text, platform="manual"))
        risk_result = (detection.get("results") or [{}])[0]
        if text and not event_report_data:
            event_report_data = build_event_report(text=text, risk_result=risk_result, topic=topic)
        if text and not governance_data:
            governance_data = build_governance_package(
                text=text,
                detection=detection,
                event_report=event_report_data,
                topic=topic,
            )
        path = export_governance_report(
            event_report=event_report_data,
            governance_package=governance_data,
            detection=detection,
            fmt=fmt,
            topic=topic,
        )
        return jsonify({
            "code": 200,
            "data": {
                "filename": path.name,
                "download_url": f"/api/risk/download/{path.name}",
            }
        })
    except Exception as e:
        logger.error("[RiskAPI] 报告导出失败: %s", e, exc_info=True)
        return jsonify({"code": 500, "message": str(e)}), 500


@risk_bp.route('/download/<path:filename>', methods=['GET'])
def download_export(filename):
    from .governance_agent import EXPORT_DIR

    return send_from_directory(EXPORT_DIR, filename, as_attachment=True)


# ── 查询 ──


@risk_bp.route('/status', methods=['GET'])
def list_tasks():
    if _agent_mode == "local":
        tasks = sorted(
            _memory_tasks.values(),
            key=lambda item: item.get("created_at", ""),
            reverse=True,
        )
        return jsonify({"code": 200, "data": tasks[:20]})

    from InsightEngine.utils.db import fetch_all

    try:
        rows = _run_async(
            fetch_all(
                "SELECT t.task_id, t.topic, t.status, t.total_items, t.processed_items, "
                "t.risk_level, t.risk_color, t.created_at, "
                "COALESCE(d.risk_level_cn, "
                "  CASE t.risk_level WHEN 'high' THEN '高风险' "
                "  WHEN 'medium' THEN '中风险' WHEN 'low' THEN '低风险' END) as risk_level_cn, "
                "d.rule_matched as decision_rule "
                "FROM risk_detection_tasks t "
                "LEFT JOIN risk_decisions d ON t.task_id = d.task_id "
                "ORDER BY t.created_at DESC LIMIT 20"
            )
        )
        return jsonify({"code": 200, "data": [dict(r) for r in rows]})
    except Exception as e:
        return jsonify({"code": 500, "message": str(e)})


@risk_bp.route('/status/<task_id>', methods=['GET'])
def get_status(task_id):
    if _agent_mode == "local":
        task = _memory_tasks.get(task_id)
        if not task:
            return jsonify({"code": 404, "message": "任务不存在"}), 404
        return jsonify({"code": 200, "data": task})

    from InsightEngine.utils.db import fetch_all

    try:
        rows = _run_async(
            fetch_all(
                "SELECT t.*, "
                "COALESCE(d.risk_level_cn, "
                "  CASE t.risk_level WHEN 'high' THEN '高风险' "
                "  WHEN 'medium' THEN '中风险' WHEN 'low' THEN '低风险' END) as risk_level_cn "
                "FROM risk_detection_tasks t "
                "LEFT JOIN risk_decisions d ON t.task_id = d.task_id "
                "WHERE t.task_id = :tid",
                {"tid": task_id}
            )
        )
    except Exception as e:
        return jsonify({"code": 500, "message": str(e)})

    if not rows:
        return jsonify({"code": 404, "message": "任务不存在"}), 404
    return jsonify({"code": 200, "data": dict(rows[0])})


@risk_bp.route('/result/<task_id>', methods=['GET'])
def get_result(task_id):
    if _agent_mode == "local":
        task = _memory_tasks.get(task_id)
        if not task:
            return jsonify({"code": 404, "message": "任务不存在"}), 404
        return jsonify({
            "code": 200,
            "data": {
                "task": task,
                "results": _mask_sensitive_payload(_memory_results.get(task_id, [])),
                "decision": _memory_decisions.get(task_id, {}),
            }
        })

    from InsightEngine.utils.db import fetch_all

    async def _fetch_all():
        task_rows = await fetch_all(
            "SELECT * FROM risk_detection_tasks WHERE task_id = :tid", {"tid": task_id})
        result_rows = await fetch_all(
            "SELECT * FROM risk_detection_results WHERE task_id = :tid "
            "ORDER BY overall_harmfulness DESC", {"tid": task_id})
        decision_rows = await fetch_all(
            "SELECT * FROM risk_decisions WHERE task_id = :tid", {"tid": task_id})
        return task_rows, result_rows, decision_rows

    try:
        task_rows, result_rows, decision_rows = _run_async(_fetch_all())
    except Exception as e:
        return jsonify({"code": 500, "message": str(e)})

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
    if _agent_mode == "local":
        results = [
            row for row in _memory_results.get(task_id, [])
            if row.get("overall_harmfulness", 0) >= 0.7
        ]
        return jsonify({"code": 200, "data": _mask_sensitive_payload(results)})

    from InsightEngine.utils.db import fetch_all

    try:
        rows = _run_async(
            fetch_all("SELECT * FROM risk_detection_results "
                       "WHERE task_id = :tid AND overall_harmfulness >= 0.7 "
                       "ORDER BY overall_harmfulness DESC", {"tid": task_id})
        )
        return jsonify({"code": 200, "data": [dict(r) for r in rows]})
    except Exception as e:
        return jsonify({"code": 500, "message": str(e)})


@risk_bp.route('/stats/<task_id>', methods=['GET'])
def get_stats(task_id):
    if _agent_mode == "local":
        results = _memory_results.get(task_id, [])
        if not results:
            return jsonify({"code": 404}), 404
        total = len(results)
        avg = lambda key: sum(float(row.get(key) or 0) for row in results) / total
        return jsonify({
            "code": 200,
            "data": {
                "total": total,
                "high_risk": len([r for r in results if r.get("overall_harmfulness", 0) >= 0.7]),
                "medium_risk": len([
                    r for r in results
                    if 0.4 <= r.get("overall_harmfulness", 0) < 0.7
                ]),
                "avg_harmfulness": round(avg("overall_harmfulness"), 4),
                "avg_rumor": round(avg("rumor_confidence"), 4),
                "avg_cyberbullying": round(avg("cyberbullying_confidence"), 4),
                "avg_improper": round(avg("improper_confidence"), 4),
                "avg_privacy_leak": round(avg("privacy_leak_confidence"), 4),
            }
        })

    from InsightEngine.utils.db import fetch_all

    try:
        rows = _run_async(
            fetch_all("""
                SELECT
                    COUNT(*) as total,
                    COUNT(*) FILTER (WHERE overall_harmfulness >= 0.7) as high_risk,
                    COUNT(*) FILTER (WHERE overall_harmfulness >= 0.4
                                     AND overall_harmfulness < 0.7) as medium_risk,
                    AVG(overall_harmfulness) as avg_harmfulness,
                    AVG(rumor_confidence) as avg_rumor,
                    AVG(cyberbullying_confidence) as avg_cyberbullying,
                    AVG(improper_confidence) as avg_improper,
                    AVG(privacy_leak_confidence) as avg_privacy_leak
                FROM risk_detection_results WHERE task_id = :tid
            """, {"tid": task_id})
        )
    except Exception as e:
        return jsonify({"code": 500, "message": str(e)})

    if not rows:
        return jsonify({"code": 404}), 404
    return jsonify({"code": 200, "data": dict(rows[0])})


# ── 平台 Cookie / 爬取 ──

_COOKIE_FILE = pathlib.Path(__file__).resolve().parent / "data" / "cookies.json"
_CRAWLER_MAP = {
    "weibo": "wb", "douyin": "dy", "bilibili": "bili",
    "xiaohongshu": "xhs", "kuaishou": "ks", "zhihu": "zhihu", "tieba": "tieba",
}
_PLATFORM_NAMES = {
    "weibo": "微博", "douyin": "抖音", "bilibili": "B站",
    "xiaohongshu": "小红书", "kuaishou": "快手", "zhihu": "知乎", "tieba": "贴吧",
}
_KEY_COOKIES = {
    "weibo": ["SUB", "SSOLoginState"],
    "douyin": ["LOGIN_STATUS", "sessionid"],
    "bilibili": ["SESSDATA", "DedeUserID"],
    "xiaohongshu": ["web_session"],
    "kuaishou": ["passToken", "userId"],
    "tieba": ["BDUSS", "STOKEN"],
    "zhihu": ["z_c0"],
}
_crawl_progress: dict = {}


def _load_cookies():
    if _COOKIE_FILE.exists():
        try:
            return json.loads(_COOKIE_FILE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def _save_cookies(cookies):
    _COOKIE_FILE.parent.mkdir(parents=True, exist_ok=True)
    _COOKIE_FILE.write_text(json.dumps(cookies, ensure_ascii=False, indent=2), encoding="utf-8")


def _check_cookie_active(platform, cookie_str):
    """判断 cookie 是否含该平台核心鉴权字段且值非空。

    旧实现 ``f"{k}=" in cookie_str`` 是纯子串匹配，会把 ``SUB=;``（值为空、
    实际已失效或复制时漏掉值）误判为已登录——表现为「没写入有效 cookie 却
    显示已登录」(#3)。改为解析出每个键值对，要求目标 key 精确命中且 value
    去空白后非空。中文分号等先经 :func:`_normalize_cookie_str` 归一化。
    """
    if not cookie_str:
        return False
    cookie_str = _normalize_cookie_str(cookie_str)
    keys = _KEY_COOKIES.get(platform, [])
    if not keys:
        return False
    # 解析 key=value 对：value 取到下一个 ';' 之前的全部内容
    pairs = {}
    for part in cookie_str.split(";"):
        part = part.strip()
        if "=" not in part:
            continue
        k, _, v = part.partition("=")
        k = k.strip()
        if k:
            pairs[k] = v.strip()
    return any(key in pairs and pairs[key] for key in keys)


def _normalize_cookie_str(cookie_str: str) -> str:
    """归一化 cookie 字符串。

    - 中文分号 ``；`` / 中文逗号 ``，`` → 英文 ``;``（用户从中文界面复制时常带入）
    - 去掉每段首尾空白、丢弃空段、统一为 ``"; "`` 分隔
    """
    if not cookie_str:
        return ""
    cookie_str = cookie_str.replace("；", ";").replace("，", ",")
    parts = [p.strip() for p in cookie_str.split(";") if p.strip()]
    return "; ".join(parts)


def _empty_platform_counts() -> dict:
    return {platform: 0 for platform in _PLATFORM_NAMES}


def _demo_crawl_result(platform: str, keywords: list, max_notes: int) -> dict:
    keyword_factor = max(1, len([k for k in keywords if str(k).strip()]))
    base = max(3, min(int(max_notes or 10), 50))
    platform_weight = {
        "weibo": 1.0,
        "douyin": 0.86,
        "bilibili": 0.62,
        "xiaohongshu": 0.58,
        "kuaishou": 0.52,
        "zhihu": 0.46,
        "tieba": 0.4,
    }.get(platform, 0.5)
    notes = max(1, int(base * platform_weight))
    comments = notes * (2 + keyword_factor)
    return {
        "success": True,
        "demo_mode": True,
        "notes_count": notes,
        "comments_count": comments,
        "message": "未检测到可用真实采集依赖或Cookie，已生成演示采集投影。",
    }


@risk_bp.route('/platforms', methods=['GET'])
def get_platforms():
    cookies = _load_cookies()
    platforms = []
    for pid, name in _PLATFORM_NAMES.items():
        cookie_str = cookies.get(pid, "")
        active = _check_cookie_active(pid, cookie_str)
        platforms.append({
            "id": pid,
            "name": name,
            "active": active,
            "key_cookies": _KEY_COOKIES.get(pid, []),
        })
    return jsonify({"code": 200, "data": platforms})


@risk_bp.route('/cookie/<platform>', methods=['POST'])
def save_cookie(platform):
    if platform not in _PLATFORM_NAMES:
        return jsonify({"code": 400, "message": "不支持的平台"}), 400
    data = request.get_json(silent=True) or {}
    cookie_str = data.get('cookie', '').strip()
    cookies = _load_cookies()

    # 空串 = 清除该平台配置：旧实现一律拦截空串，导致用户无法通过 UI 删除
    # 已失效的 cookie，旧值残留在 cookies.json 里持续显示「已登录」(#3 衍生)。
    if not cookie_str:
        if platform in cookies:
            cookies.pop(platform, None)
            _save_cookies(cookies)
        return jsonify({
            "code": 200,
            "message": f"{_PLATFORM_NAMES[platform]} Cookie已清除",
            "data": {"active": False},
        })

    # 归一化（中文分号等）后再存储，避免后续传给爬虫时 cookie header 格式错误。
    cookie_str = _normalize_cookie_str(cookie_str)
    cookies[platform] = cookie_str
    _save_cookies(cookies)
    active = _check_cookie_active(platform, cookie_str)
    message = f"{_PLATFORM_NAMES[platform]} Cookie已保存"
    if not active:
        # 已保存但核心鉴权字段缺失或值为空：提示用户当前无法识别为有效登录。
        message = f"{_PLATFORM_NAMES[platform]} Cookie已保存，但未检测到有效核心字段，状态显示未登录"
    return jsonify({
        "code": 200,
        "message": message,
        "data": {"active": active},
    })


@risk_bp.route('/crawl', methods=['POST'])
def start_crawl():
    global _crawl_progress
    if _crawl_progress.get("status") == "running":
        return jsonify({"code": 409, "message": "已有爬取任务正在运行"}), 409

    data = request.get_json(silent=True) or {}
    keywords = data.get('keywords', [])
    platforms = data.get('platforms', [])
    max_notes = data.get('max_notes', 50)

    if not keywords:
        return jsonify({"code": 400, "message": "请输入关键词"}), 400
    if not platforms:
        platforms = list(_PLATFORM_NAMES.keys())

    cookies = _load_cookies()
    missing = [p for p in platforms if not _check_cookie_active(p, cookies.get(p, ""))]
    demo_mode = bool(missing)

    _crawl_progress = {
        "status": "running",
        "total_platforms": len(platforms),
        "completed_platforms": 0,
        "current_platform": None,
        "total_notes": 0,
        "total_comments": 0,
        "errors": [],
        "platform_results": {},
        "demo_mode": demo_mode,
        "warnings": [
            f"{'、'.join(_PLATFORM_NAMES.get(p, p) for p in missing)} 未配置Cookie，已切换为演示采集投影。"
        ] if missing else [],
    }

    def _run():
        global _crawl_progress
        try:
            crawler = None
            if not demo_mode:
                try:
                    from MindSpider.DeepSentimentCrawling.platform_crawler import PlatformCrawler
                    crawler = PlatformCrawler()
                except Exception as e:
                    _crawl_progress["demo_mode"] = True
                    _crawl_progress["warnings"].append(
                        f"真实爬虫依赖不可用，已切换为演示采集投影: {e}"
                    )
            for p in platforms:
                _crawl_progress["current_platform"] = _PLATFORM_NAMES.get(p, p)
                cookie_str = cookies.get(p, "")
                crawler_key = _CRAWLER_MAP.get(p, p)
                try:
                    if _crawl_progress.get("demo_mode") or crawler is None:
                        result = _demo_crawl_result(p, keywords, max_notes)
                    else:
                        result = crawler.run_crawler(
                            platform=crawler_key,
                            keywords=keywords,
                            login_type="cookie",
                            max_notes=max_notes,
                            cookie_string=cookie_str,
                        )
                    _crawl_progress["platform_results"][p] = result
                    _crawl_progress["total_notes"] += result.get("notes_count", 0)
                    _crawl_progress["total_comments"] += result.get("comments_count", 0)
                    if not result.get("success", False):
                        # result.get('error') 由 run_crawler 透传（如 ModuleNotFoundError）；
                        # 兜底再带上 return_code，避免只显示「未知错误」掩盖真实原因。
                        err = result.get('error') or f"子进程退出(code={result.get('return_code', '?')})"
                        _crawl_progress["errors"].append(
                            f"{_PLATFORM_NAMES.get(p, p)}: {err}")
                except Exception as e:
                    _crawl_progress["errors"].append(f"{_PLATFORM_NAMES.get(p, p)}: {e}")
                    logger.error("[RiskAPI] %s 爬取异常: %s", p, e, exc_info=True)
                _crawl_progress["completed_platforms"] += 1
            _crawl_progress["status"] = "completed"
            _crawl_progress["current_platform"] = None
        except Exception as e:
            _crawl_progress["status"] = "error"
            _crawl_progress["errors"].append(str(e))
            logger.error("[RiskAPI] 爬取异常: %s", e, exc_info=True)

    threading.Thread(target=_run, daemon=True).start()
    return jsonify({"code": 200, "message": "爬取任务已启动"})


@risk_bp.route('/crawl/status', methods=['GET'])
def get_crawl_status():
    return jsonify({"code": 200, "data": _crawl_progress})


@risk_bp.route('/data-counts', methods=['GET'])
def get_data_counts():
    tables = {
        "weibo": ["weibo_note", "weibo_note_comment"],
        "douyin": ["douyin_aweme", "douyin_aweme_comment"],
        "bilibili": ["bilibili_video", "bilibili_video_comment"],
        "xiaohongshu": ["xhs_note", "xhs_note_comment"],
        "kuaishou": ["kuaishou_video", "kuaishou_video_comment"],
        "zhihu": ["zhihu_content", "zhihu_comment"],
        "tieba": ["tieba_note", "tieba_comment"],
    }

    async def _count():
        from InsightEngine.utils.db import fetch_all

        result = {}
        for platform, table_list in tables.items():
            total = 0
            for table in table_list:
                try:
                    rows = await fetch_all(f'SELECT COUNT(*) as cnt FROM "{table}"')
                    total += dict(rows[0])["cnt"]
                except Exception:
                    pass
            result[platform] = total
        return result

    try:
        counts = _run_async(_count())
        return jsonify({"code": 200, "data": counts})
    except Exception as e:
        logger.warning("[RiskAPI] 数据量统计不可用，返回本地演示统计: %s", e)
        counts = _empty_platform_counts()
        for platform, result in (_crawl_progress.get("platform_results") or {}).items():
            counts[platform] = result.get("notes_count", 0) + result.get("comments_count", 0)
        return jsonify({
            "code": 200,
            "message": "数据库统计不可用，已返回本地演示统计",
            "data": counts,
            "demo": True,
        })
