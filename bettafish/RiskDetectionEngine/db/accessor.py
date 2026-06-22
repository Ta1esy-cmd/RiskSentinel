import json
import logging
from datetime import datetime

from InsightEngine.utils.db import fetch_all, execute_write

logger = logging.getLogger(__name__)


def _safe_int(v) -> int:
    try:
        return int(str(v).replace(",", "").strip() or 0)
    except (ValueError, TypeError):
        return 0


def _normalize_time(raw) -> int:
    """统一 bigint 秒级时间戳与字符串日期为 int 秒，失败回退 0。

    MediaCrawler 各表时间字段类型不一：bilibili/douyin/kuaishou/weibo 是 bigint
    秒级时间戳，xhs=time(bigint)，zhihu=created_time(字符串秒戳)，tieba=publish_time
    ("YYYY-MM-DD HH:MM:SS")。SQL 层无法跨类型 ORDER BY，这里统一转 int 秒后排序。
    个别字段是毫秒级时间戳（13 位）或脏数据，统一裁剪/兜底。
    """
    if not raw:
        return 0
    s = str(raw).strip()
    if not s or s == "0":
        return 0
    if s.isdigit():
        n = int(s)
        # 毫秒级时间戳（13 位）转秒；秒级一般 10 位。边界 1e12 = 2001-09-09。
        if n > 10_000_000_000:
            n //= 1000
        return n
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%Y/%m/%d %H:%M:%S", "%Y/%m/%d"):
        try:
            return int(datetime.strptime(s, fmt).timestamp())
        except ValueError:
            continue
    return 0


def _fmt_time(t: int) -> str:
    """安全格式化时间戳，非法值（负数/未来过远）兜底为"未知时间"。"""
    if not t or t < 0 or t > 2_000_000_000:
        return "未知时间"
    try:
        return datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M")
    except (OSError, ValueError, OverflowError):
        return "未知时间"


async def fetch_content_by_topic(topic: str, limit: int = 50) -> list:
    # (table, title_col, content_col, author_col, url_col, time_col, user_id_col, liked_col, comment_col)
    tables_config = [
        ("bilibili_video", "title", "desc", "nickname", "video_url", "create_time", "user_id", "liked_count", "video_comment"),
        ("douyin_aweme", "title", "desc", "nickname", "aweme_url", "create_time", "user_id", "liked_count", "comment_count"),
        ("weibo_note", "content", "content", "nickname", "note_url", "create_time", "user_id", "liked_count", "comments_count"),
        ("xhs_note", "title", "desc", "nickname", "note_url", "time", "user_id", "liked_count", "comment_count"),
        ("kuaishou_video", "title", "desc", "nickname", "video_url", "create_time", "user_id", "liked_count", "viewd_count"),
        ("zhihu_content", "title", "content_text", "user_nickname", "content_url", "created_time", "user_id", "voteup_count", "comment_count"),
        ("tieba_note", "title", "desc", "user_nickname", "note_url", "publish_time", "user_link", "total_replay_num", "total_replay_num"),
    ]

    all_items = []
    # 每表多拉一些再排序：避免大表被 limit//7 平摊后只贡献个位数。
    # 上限取 limit 的 1.5 倍（且不低于 30），总池排序后切片 limit，保证最终不超 limit。
    fetch_per_table = max(int(limit * 1.5), 30)

    for table, title_col, content_col, author_col, url_col, time_col, user_id_col, liked_col, comment_col in tables_config:
        try:
            # 列名一律加双引号：content/desc/nickname 等，其中 "desc" 是 PostgreSQL 保留字
            # (ORDER BY ... DESC)，裸写 COALESCE(desc,...) 会语法错误、整表查询失败。
            query = f"""
                SELECT id, '{table}' as source_table,
                       COALESCE("{title_col}", '') as title,
                       COALESCE("{content_col}", '') as content,
                       COALESCE("{author_col}", '') as author,
                       COALESCE("{url_col}", '') as url,
                       COALESCE("{user_id_col}"::text, '') as user_id,
                       COALESCE("{time_col}"::text, '0') as time_raw,
                       COALESCE("{liked_col}"::text, '0') as liked_raw,
                       COALESCE("{comment_col}"::text, '0') as comment_raw
                FROM "{table}"
                WHERE "{title_col}" ILIKE :term OR "{content_col}" ILIKE :term
                   OR "source_keyword" ILIKE :term
                ORDER BY id DESC LIMIT :lim
            """
            rows = await fetch_all(query, {"term": f"%{topic}%", "lim": fetch_per_table})
        except Exception as e:
            # 暴露异常而非静默吞掉：历史上 5 张表因 "desc" 保留字报错被这里吞掉，
            # 导致只分析了少数表的数据，问题极难发现。
            logger.warning("[accessor] 查询表 %s 失败，已跳过：%s", table, str(e)[:160])
            continue
        for r in rows:
            t = _normalize_time(r.get("time_raw"))
            r["platform"] = table.split("_")[0]
            r["time"] = t
            r["time_str"] = _fmt_time(t)
            r["liked"] = _safe_int(r.get("liked_raw"))
            r["comment"] = _safe_int(r.get("comment_raw"))
            all_items.append(r)

    all_items.sort(key=lambda x: x.get("time", 0), reverse=True)
    return all_items[:limit]


async def fetch_comments_by_topic(topic: str, limit: int = 50) -> list:
    # (table, nick_col, user_col, parent_post_col) —— 评论表列名也不统一
    comment_config = [
        ("bilibili_video_comment", "nickname", "user_id", "video_id"),
        ("douyin_aweme_comment", "nickname", "user_id", "aweme_id"),
        ("kuaishou_video_comment", "nickname", "user_id", "video_id"),
        ("weibo_note_comment", "nickname", "user_id", "note_id"),
        ("xhs_note_comment", "nickname", "user_id", "note_id"),
        ("zhihu_comment", "user_nickname", "user_id", "content_id"),
        ("tieba_comment", "user_nickname", "user_link", "note_id"),
    ]
    all_items = []
    fetch_per_table = max(int(limit * 1.5), 20)

    for table, nick_col, user_col, post_col in comment_config:
        try:
            query = f"""
                SELECT id, '{table}' as source_table,
                       COALESCE("content", '') as content,
                       COALESCE("{nick_col}", '') as author,
                       COALESCE("{user_col}"::text, '') as user_id,
                       COALESCE("add_ts", 0) as time_raw,
                       COALESCE("{post_col}"::text, '') as parent_post_id,
                       COALESCE("sub_comment_count"::text, '0') as sub_raw
                FROM "{table}"
                WHERE "content" ILIKE :term
                ORDER BY id DESC LIMIT :lim
            """
            rows = await fetch_all(query, {"term": f"%{topic}%", "lim": fetch_per_table})
        except Exception as e:
            logger.warning("[accessor] 查询评论表 %s 失败，已跳过：%s", table, str(e)[:160])
            continue
        for r in rows:
            t = _normalize_time(r.get("time_raw"))
            r["platform"] = table.split("_")[0]
            r["title"] = r["content"][:60]
            r["url"] = ""
            r["time"] = t
            r["time_str"] = _fmt_time(t)
            r["liked"] = _safe_int(r.get("sub_raw"))
            r["comment"] = 0
            all_items.append(r)

    all_items.sort(key=lambda x: x.get("time", 0), reverse=True)
    return all_items[:limit]


async def create_task(task_id: str, topic: str):
    await execute_write(
        """INSERT INTO risk_detection_tasks (task_id, topic, status, created_at)
           VALUES (:task_id, :topic, 'pending', CURRENT_TIMESTAMP)""",
        {"task_id": task_id, "topic": topic}
    )


async def update_task(task_id: str, updates: dict):
    if not updates:
        return
    set_parts = [f"{k} = :{k}" for k in updates.keys()]
    query = f"UPDATE risk_detection_tasks SET {', '.join(set_parts)} WHERE task_id = :task_id"
    params = {"task_id": task_id, **updates}
    await execute_write(query, params)


async def write_detection_result(record: dict):
    query = """
        INSERT INTO risk_detection_results (
            task_id, source_table, source_id, content_text, platform,
            rumor_confidence, cyberbullying_confidence, improper_confidence,
            privacy_leak_confidence, risk_tags, risk_tags_en, dominant_tag, overall_harmfulness,
            violation_segments, judgment_basis, verdict, multi_label,
            fusion_detail, workflow_trace,
            rumor_detail, cyberbullying_detail, improper_detail, privacy_leak_detail
        ) VALUES (
            :task_id, :source_table, :source_id, :content_text, :platform,
            :rumor_confidence, :cyberbullying_confidence, :improper_confidence,
            :privacy_leak_confidence, CAST(:risk_tags AS jsonb), CAST(:risk_tags_en AS jsonb), :dominant_tag, :overall_harmfulness,
            CAST(:violation_segments AS jsonb), :judgment_basis, :verdict, :multi_label,
            CAST(:fusion_detail AS jsonb), CAST(:workflow_trace AS jsonb),
            CAST(:rumor_detail AS jsonb), CAST(:cyberbullying_detail AS jsonb),
            CAST(:improper_detail AS jsonb), CAST(:privacy_leak_detail AS jsonb)
        )
    """
    params = {**record}
    for key in (
        "risk_tags", "risk_tags_en", "violation_segments", "workflow_trace",
        "rumor_detail", "cyberbullying_detail", "improper_detail",
        "privacy_leak_detail", "fusion_detail"
    ):
        val = params.get(key)
        default_value = [] if key in ("risk_tags", "risk_tags_en", "violation_segments", "workflow_trace") else {}
        params[key] = json.dumps(val if val is not None else default_value, ensure_ascii=False)
    if not isinstance(params.get("judgment_basis"), str):
        params["judgment_basis"] = json.dumps(params.get("judgment_basis", ""), ensure_ascii=False)
    await execute_write(query, params)


async def write_decision(task_id: str, decision: dict):
    query = """
        INSERT INTO risk_decisions (
            task_id, risk_level, risk_level_cn, risk_color,
            trigger_report, report_type, rule_matched,
            high_risk_ratio, category_summary, top_platforms, suggestions
        ) VALUES (
            :task_id, :risk_level, :risk_level_cn, :risk_color,
            :trigger_report, :report_type, :rule_matched,
            :high_risk_ratio, CAST(:category_summary AS jsonb),
            CAST(:top_platforms AS jsonb), CAST(:suggestions AS jsonb)
        )
    """
    params = {**decision, "task_id": task_id}
    for key in ("category_summary", "top_platforms", "suggestions"):
        params[key] = json.dumps(params.get(key, {} if key != "suggestions" else []), ensure_ascii=False)
    await execute_write(query, params)
