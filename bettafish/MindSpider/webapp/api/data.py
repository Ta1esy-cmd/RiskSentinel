"""Data browsing / content query REST API."""
from flask import Blueprint, request, jsonify, current_app
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import text

data_bp = Blueprint("data", __name__)

# Per-platform column mapping.
PLATFORMS = {
    "xiaohongshu": {
        "table": "xhs_note",
        "comment_table": "xhs_note_comment",
        "comment_fk_col": "note_id",
        "content_pk_col": "note_id",
        "title_col": "title",
        "content_col": '"desc"',
        "likes_col": "liked_count",
        "comments_col": "comment_count",
        "shares_col": "share_count",
        "publish_col": "time",
        "publish_unit": "ms",
    },
    "douyin": {
        "table": "douyin_aweme",
        "comment_table": "douyin_aweme_comment",
        "comment_fk_col": "aweme_id",
        "content_pk_col": "aweme_id",
        "title_col": "title",
        "content_col": '"desc"',
        "likes_col": "liked_count",
        "comments_col": "comment_count",
        "shares_col": "share_count",
        "publish_col": "create_time",
        "publish_unit": "s",
    },
    "bilibili": {
        "table": "bilibili_video",
        "comment_table": "bilibili_video_comment",
        "comment_fk_col": "video_id",
        "content_pk_col": "video_id",
        "title_col": "title",
        "content_col": '"desc"',
        "likes_col": "liked_count",
        "comments_col": "video_comment",
        "shares_col": "video_share_count",
        "publish_col": "create_time",
        "publish_unit": "s",
    },
    "weibo": {
        "table": "weibo_note",
        "comment_table": "weibo_note_comment",
        "comment_fk_col": "note_id",
        "content_pk_col": "note_id",
        "title_col": "content",  # weibo uses content as "title"
        "content_col": "content",
        "likes_col": "liked_count",
        "comments_col": "comments_count",
        "shares_col": "shared_count",
        "publish_col": "create_time",
        "publish_unit": "s",
    },
    "kuaishou": {
        "table": "kuaishou_video",
        "comment_table": None,
        "title_col": "title",
        "content_col": '"desc"',
        "likes_col": "liked_count",
        "comments_col": "0",
        "shares_col": "0",
    },
    "tieba": {
        "table": "tieba_note",
        "comment_table": "tieba_comment",
        "title_col": "title",
        "content_col": '"desc"',
        "likes_col": "0",
        "comments_col": "0",
        "shares_col": "0",
    },
    "zhihu": {
        "table": "zhihu_content",
        "comment_table": "zhihu_comment",
        "title_col": "title",
        "content_col": "''",
        "likes_col": "0",
        "comments_col": "0",
        "shares_col": "0",
    },
}


def _get_db() -> SQLAlchemy:
    return current_app.extensions["sqlalchemy"]


def _row_to_dict(row) -> dict:
    result = {}
    mapping = row._mapping
    for key in mapping.keys():
        val = mapping[key]
        if hasattr(val, "isoformat"):
            val = val.isoformat()
        result[key] = val
    return result


@data_bp.route("/task-options", methods=["GET"])
def task_options():
    """Return task list for dropdown selector."""
    from ..models.task import CrawlTask
    db = _get_db()
    tasks = db.session.query(CrawlTask).order_by(CrawlTask.created_at.desc()).limit(50).all()
    result = []
    for t in tasks:
        created = t.created_at.strftime("%m-%d %H:%M") if t.created_at else ""
        result.append({
            "task_id": t.task_id,
            "topic": t.topic,
            "label": f"{t.topic} ({created})" if created else t.topic,
        })
    return jsonify({"success": True, "tasks": result})


@data_bp.route("", methods=["GET"])
def query_content():
    """Query content across platforms.

    Query parameters:
        platform  - comma-separated platform names or 'all' (default)
        keyword   - LIKE search on title/content/source_keyword
        page      - page number (default 1)
        page_size - items per page (default 20)
    """
    platform_param = request.args.get("platform", "all")
    keyword = request.args.get("keyword")
    task_id = request.args.get("task_id")
    page = request.args.get("page", 1, type=int)
    page_size = request.args.get("page_size", 20, type=int)

    # Resolve task_id to keywords for filtering via source_keyword
    task_keywords = None
    if task_id:
        _db = _get_db()
        from ..models.task import CrawlTask
        import json as _json
        _task = _db.session.query(CrawlTask).filter_by(task_id=task_id).first()
        if _task:
            kws = _json.loads(_task.keywords) if _task.keywords and isinstance(_task.keywords, str) else (_task.keywords or [])
            if kws:
                task_keywords = kws

    # Resolve platforms
    if not platform_param or platform_param.lower() == "all":
        selected = list(PLATFORMS.keys())
    else:
        selected = [p.strip() for p in platform_param.split(",") if p.strip() in PLATFORMS]

    if not selected:
        return jsonify({"success": False, "error": "Invalid platform"}), 400

    db = _get_db()
    all_items = []
    total = 0

    for plat_name in selected:
        p = PLATFORMS[plat_name]
        table = p["table"]

        conditions = []
        params = {}

        if keyword:
            conditions.append(
                f"({p['title_col']} LIKE :kw OR {p['content_col']} LIKE :kw OR source_keyword LIKE :kw)"
            )
            params["kw"] = f"%{keyword}%"

        if task_keywords:
            placeholders = ", ".join(f":tk{i}" for i in range(len(task_keywords)))
            conditions.append(f"source_keyword IN ({placeholders})")
            for i, kw in enumerate(task_keywords):
                params[f"tk{i}"] = kw

        where = (" WHERE " + " AND ".join(conditions)) if conditions else ""

        # Get count for this platform
        cnt = db.session.execute(text(f"SELECT COUNT(*) FROM {table}{where}"), params).scalar() or 0
        total += cnt
        if cnt == 0:
            continue

        # Fetch ALL matching rows (no LIMIT/OFFSET per table)
        publish_col = p.get("publish_col")
        publish_unit = p.get("publish_unit", "s")
        publish_expr = (
            f"({publish_col} * 1000)" if publish_col and publish_unit == "s"
            else publish_col if publish_col
            else "NULL"
        )

        sql = (
            f"SELECT id, {p['title_col']} AS title, {p['content_col']} AS content, "
            f"source_keyword, add_ts, "
            f"{publish_expr} AS publish_ts, "
            f"{p['likes_col']} AS liked_count, "
            f"{p['comments_col']} AS comments_count, "
            f"{p['shares_col']} AS share_count, "
            f"nickname, "
            f"'{plat_name}' AS platform, '{table}' AS content_table "
            f"FROM {table}{where} "
            f"ORDER BY add_ts DESC NULLS LAST"
        )

        rows = db.session.execute(text(sql), params).fetchall()
        for r in rows:
            d = _row_to_dict(r)
            d["platform"] = plat_name
            d["content_table"] = table
            all_items.append(d)

    # Sort combined results by add_ts descending, then paginate in Python
    all_items.sort(key=lambda x: x.get("add_ts") or "", reverse=True)
    start = (page - 1) * page_size
    end = start + page_size
    page_items = all_items[start:end]

    return jsonify({
        "success": True,
        "total": total,
        "page": page,
        "page_size": page_size,
        "data": page_items,
    })


@data_bp.route("/<content_table>/<int:content_id>", methods=["GET"])
def get_content_detail(content_table: str, content_id: int):
    """Fetch a single content item and its comments."""
    platform_name = None
    comment_table = None
    for name, cfg in PLATFORMS.items():
        if cfg["table"] == content_table:
            platform_name = name
            comment_table = cfg["comment_table"]
            break

    if platform_name is None:
        return jsonify({"success": False, "error": f"Unknown table: {content_table}"}), 400

    if not content_table.replace("_", "").isalnum():
        return jsonify({"success": False, "error": "Invalid table name"}), 400

    db = _get_db()

    row = db.session.execute(
        text(f"SELECT *, '{platform_name}' AS platform FROM {content_table} WHERE id = :cid"),
        {"cid": content_id},
    ).fetchone()
    if not row:
        return jsonify({"success": False, "error": "Not found"}), 404

    content = _row_to_dict(row)

    # Look up comments using the platform-specific content ID
    comments = []
    if comment_table:
        fk_col = cfg["comment_fk_col"]
        pk_col = cfg["content_pk_col"]
        platform_content_id = content.get(pk_col)
        if platform_content_id:
            comment_rows = db.session.execute(
                text(f"SELECT * FROM {comment_table} WHERE {fk_col} = :pcid ORDER BY add_ts DESC"),
                {"pcid": platform_content_id},
            ).fetchall()
            comments = [_row_to_dict(r) for r in comment_rows]

    return jsonify({"success": True, "content": content, "comments": comments})


# ---------- Word cloud ----------

import re
import base64
import io
import os
from collections import Counter

import jieba
from wordcloud import WordCloud
from matplotlib.colors import LinearSegmentedColormap

# Common Chinese stop words
_STOPWORDS = set(
    "的 了 在 是 我 有 和 就 不 人 都 一 一个 上 也 很 到 说 要 去 你 会 着 没有 看 好 自己 "
    "这 他 她 它 们 那 里 为 什么 吗 吧 呢 啊 哦 哈 嗯 呀 啦 嘛 喔 哎 哟 嘿 呗 么 的了 把 被 "
    "让 给 从 对 与 向 比 等 但 而 或 如果 因为 所以 虽然 可是 然后 不过 可以 这个 那个 "
    "怎么 哪 里 什么时候 多少 几 谁 为什么 这样 那样 什么 怎样 每 各 另 其中 之 其 "
    "还 又 再 已 曾 刚 正 将 要 能 得 地 做 没 没 这个 那些 这些 那些 它的 我的 你的 "
    "他的 她的 我们 你们 他们 她们 它们".split()
)


def _get_font_path() -> str | None:
    if os.name == "nt":
        for p in ["C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simhei.ttf", "C:/Windows/Fonts/msyh.ttf"]:
            if os.path.exists(p):
                return p
    else:
        for p in ["/System/Library/Fonts/PingFang.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"]:
            if os.path.exists(p):
                return p
    return None


def _segment_texts(texts: list[str], top_n: int = 300) -> dict[str, int]:
    """Segment texts with jieba, filter stop words, return word->count dict."""
    all_words: list[str] = []
    for t in texts:
        if not t:
            continue
        words = jieba.lcut(t)
        for w in words:
            w = w.strip()
            if len(w) < 2:
                continue
            if w in _STOPWORDS:
                continue
            if re.match(r"^[\d\s\W]+$", w):
                continue
            all_words.append(w)
    counter = Counter(all_words)
    return dict(counter.most_common(top_n))


def _generate_wordcloud_image(word_freq: dict[str, int]) -> str:
    """Generate wordcloud PNG from word frequencies, return base64 string."""
    font_path = _get_font_path()

    cmap = LinearSegmentedColormap.from_list(
        "vibrant",
        ["#FF6B6B", "#4ECDC4", "#FFE66D", "#6C5CE7", "#00B894",
         "#FDCB6E", "#E17055", "#74B9FF", "#A29BFE", "#55E6C1"],
    )

    config = {
        "background_color": "white",
        "colormap": cmap,
        "max_words": 500,
        "margin": 2,
        "prefer_horizontal": 0.6,
        "collocations": False,
        "random_state": 42,
        "width": 1600,
        "height": 1200,
        "min_font_size": 4,
    }
    if font_path:
        config["font_path"] = font_path

    wc = WordCloud(**config)
    wc.generate_from_frequencies(word_freq)

    buf = io.BytesIO()
    wc.to_image().save(buf, format="PNG")
    buf.seek(0)
    return base64.b64encode(buf.read()).decode("utf-8")


@data_bp.route("/wordcloud", methods=["GET"])
def wordcloud():
    """Generate word cloud PNG image.

    Returns JSON with base64-encoded PNG image.

    Query parameters:
        scope         - 'all' (default), 'comments', or 'content'
        content_table - required when scope='comments' for a specific post
        content_id    - required when scope='comments' for a specific post
        platform      - comma-separated filter (default 'all')
        keyword       - LIKE filter
        top_n         - max words (default 300)
    """
    scope = request.args.get("scope", "all")
    content_table = request.args.get("content_table")
    content_id = request.args.get("content_id", type=int)
    platform_param = request.args.get("platform", "all")
    keyword = request.args.get("keyword")
    top_n = request.args.get("top_n", 300, type=int)

    db = _get_db()

    # Resolve platforms
    if not platform_param or platform_param.lower() == "all":
        selected = list(PLATFORMS.keys())
    else:
        selected = [p.strip() for p in platform_param.split(",") if p.strip() in PLATFORMS]

    texts: list[str] = []

    if scope == "comments" and content_table and content_id:
        cfg = None
        for name, c in PLATFORMS.items():
            if c["table"] == content_table:
                cfg = c
                break
        if not cfg or not cfg.get("comment_table"):
            return jsonify({"success": False, "error": "No comments for this content"}), 400

        row = db.session.execute(
            text(f"SELECT {cfg['content_pk_col']} AS pk FROM {content_table} WHERE id = :cid"),
            {"cid": content_id},
        ).fetchone()
        if not row:
            return jsonify({"success": False, "error": "Content not found"}), 404

        pk_val = row[0]
        comment_rows = db.session.execute(
            text(f"SELECT content FROM {cfg['comment_table']} WHERE {cfg['comment_fk_col']} = :pk"),
            {"pk": pk_val},
        ).fetchall()
        texts = [r[0] for r in comment_rows if r[0]]

    elif scope == "comments":
        for plat_name in selected:
            cfg = PLATFORMS[plat_name]
            ct = cfg.get("comment_table")
            if not ct:
                continue
            try:
                rows = db.session.execute(text(f"SELECT content FROM {ct}")).fetchall()
                texts.extend(r[0] for r in rows if r[0])
            except Exception:
                pass

    else:
        for plat_name in selected:
            p = PLATFORMS[plat_name]
            table = p["table"]
            conditions = []
            params = {}
            if keyword:
                conditions.append(
                    f"({p['title_col']} LIKE :kw OR {p['content_col']} LIKE :kw)"
                )
                params["kw"] = f"%{keyword}%"
            where = (" WHERE " + " AND ".join(conditions)) if conditions else ""
            try:
                rows = db.session.execute(
                    text(f"SELECT {p['title_col']}, {p['content_col']} FROM {table}{where}"),
                    params,
                ).fetchall()
                for r in rows:
                    if r[0]:
                        texts.append(str(r[0]))
                    if r[1]:
                        texts.append(str(r[1]))
            except Exception:
                pass

    word_freq = _segment_texts(texts, top_n)
    if not word_freq:
        return jsonify({"success": False, "error": "No words extracted"})

    img_b64 = _generate_wordcloud_image(word_freq)
    return jsonify({"success": True, "image": img_b64, "total_texts": len(texts)})
