import psycopg2
conn = psycopg2.connect(host='localhost', port=5432, dbname='bettafish', user='postgres', password='lijiakai6688')
cur = conn.cursor()

cur.execute("SELECT DISTINCT source_keyword FROM douyin_aweme WHERE source_keyword IS NOT NULL ORDER BY source_keyword")
done = [r[0] for r in cur.fetchall()]

all_keywords = [
    "特朗普打伊朗", "伊朗导弹", "以色列轰炸", "伊朗核武器", "伊朗革命卫队",
    "福尔多核设施", "纳坦兹核设施", "波斯湾局势", "伊朗遭袭", "特朗普伊朗讲话",
    "伊朗制裁美国", "伊朗军事", "霍尔木兹海峡", "苏莱曼尼", "黎巴嫩真主党",
    "也门胡塞武装", "伊朗浓缩铀", "内塔尼亚胡伊朗", "加沙战争伊朗", "第三次世界大战",
    "美伊谈判", "伊朗停火", "特朗普中东", "伊核问题", "美伊冲突",
    "伊朗民众", "以色列铁穹", "伊朗无人机", "美国航母中东", "伊朗最高领袖",
    "红海局势", "胡塞武装红海", "伊朗俄罗斯", "伊朗中国", "美伊军力对比",
    "伊朗防空", "以色列摩萨德",
]

remaining = [k for k in all_keywords if k not in done]

print(f"已完成: {len(done)}/37")
print(f"剩余: {len(remaining)}/37")
print(f"\n已完成关键词:")
for k in done:
    cur.execute("SELECT COUNT(*) FROM douyin_aweme WHERE source_keyword=%s", (k,))
    c = cur.fetchone()[0]
    print(f"  ✅ {k}: {c} 条视频")
print(f"\n剩余关键词:")
for k in remaining:
    print(f"  ⏳ {k}")

cur.execute("SELECT COUNT(*) FROM douyin_aweme")
print(f"\n抖音总计: {cur.fetchone()[0]} 条视频, ", end="")
cur.execute("SELECT COUNT(*) FROM douyin_aweme_comment")
print(f"{cur.fetchone()[0]} 条评论")

conn.close()
