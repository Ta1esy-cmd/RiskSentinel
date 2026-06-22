import psycopg2
import json
import time
from datetime import date

conn = psycopg2.connect(
    host="localhost", port=5432, dbname="bettafish",
    user="postgres", password="lijiakai6688"
)
cur = conn.cursor()

cur.execute("SELECT DISTINCT source_keyword FROM weibo_note WHERE source_keyword IS NOT NULL")
already_crawled = set(r[0] for r in cur.fetchall())
print(f"已爬过的关键词 ({len(already_crawled)}个): {', '.join(sorted(already_crawled))}")

all_keywords = [
    "伊朗以色列", "美伊战争", "伊朗核设施", "特朗普打伊朗",
    "伊朗导弹", "以色列轰炸", "伊朗核武器", "伊朗革命卫队",
    "福尔多核设施", "纳坦兹核设施", "波斯湾局势", "伊朗遭袭",
    "特朗普伊朗讲话", "伊朗制裁美国", "伊朗军事", "霍尔木兹海峡",
    "苏莱曼尼", "黎巴嫩真主党", "也门胡塞武装", "伊朗浓缩铀",
    "内塔尼亚胡伊朗", "加沙战争伊朗", "第三次世界大战", "美伊谈判",
    "伊朗停火", "特朗普中东", "伊核问题", "美伊冲突",
    "伊朗民众", "以色列铁穹", "伊朗无人机", "美国航母中东",
    "伊朗最高领袖", "红海局势", "胡塞武装红海", "伊朗俄罗斯",
    "伊朗中国", "美伊军力对比", "伊朗防空", "以色列摩萨德",
]

remaining = [kw for kw in all_keywords if kw not in already_crawled]
print(f"\n剩余未爬关键词 ({len(remaining)}个): {', '.join(remaining)}")

keywords_json = json.dumps(remaining, ensure_ascii=False)
today = date.today()
topic_id = f"iran_israel_war_{today.strftime('%Y%m%d')}"
ts = int(time.time())

cur.execute("""
    INSERT INTO daily_topics (topic_id, topic_name, keywords, topic_description, extract_date, relevance_score, processing_status, add_ts, last_modify_ts)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
    ON CONFLICT (topic_id) DO UPDATE SET
        keywords = EXCLUDED.keywords,
        topic_description = EXCLUDED.topic_description,
        relevance_score = EXCLUDED.relevance_score,
        processing_status = EXCLUDED.processing_status,
        last_modify_ts = EXCLUDED.last_modify_ts
""", (topic_id, "美伊以战争专题", keywords_json,
      "关于美国、伊朗、以色列之间军事冲突和地缘政治紧张局势的专题分析",
      today, 1.0, "ready", ts, ts))

conn.commit()
print(f"\n成功注入剩余 {len(remaining)} 个关键词到话题: {topic_id}")
conn.close()
