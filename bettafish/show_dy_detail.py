import psycopg2

conn = psycopg2.connect(host='localhost', port=5432, dbname='bettafish', user='postgres', password='lijiakai6688')
cur = conn.cursor()

cur.execute("""
    SELECT column_name FROM information_schema.columns 
    WHERE table_name='douyin_aweme' ORDER BY ordinal_position
""")
print("douyin_aweme columns:", [r[0] for r in cur.fetchall()])

print()
print('=== 关键词/搜索词视频分布 ===')
cur.execute("""
    SELECT source_keyword, COUNT(*) as cnt 
    FROM douyin_aweme 
    WHERE source_keyword IS NOT NULL AND source_keyword != '' 
    GROUP BY source_keyword 
    ORDER BY cnt DESC 
    LIMIT 20
""")
for kw, cnt in cur.fetchall():
    print(f'  {kw}: {cnt}')

print()
print('=== 最新20条视频标题示例 ===')
cur.execute("""
    SELECT title, nickname, liked_count, comment_count 
    FROM douyin_aweme 
    ORDER BY create_time DESC NULLS LAST 
    LIMIT 20
""")
for title, nick, likes, comments in cur.fetchall():
    t = (title or '')[:50]
    print(f'  [{nick or "未知"}] {t}  (赞:{likes} 评:{comments})')

conn.close()
