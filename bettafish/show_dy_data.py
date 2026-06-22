import psycopg2

conn = psycopg2.connect(host='localhost', port=5432, dbname='bettafish', user='postgres', password='lijiakai6688')
cur = conn.cursor()

cur.execute('SELECT COUNT(*) FROM douyin_aweme')
total = cur.fetchone()[0]
cur.execute('SELECT COUNT(*) FROM douyin_aweme_comment')
total_comments = cur.fetchone()[0]
print(f'=== 抖音数据总览 ===')
print(f'视频总数: {total}')
print(f'评论总数: {total_comments}')
print()

print('=== TOP 30 视频发布者（按视频数量） ===')
cur.execute("""
    SELECT nickname, COUNT(*) as cnt 
    FROM douyin_aweme 
    WHERE nickname IS NOT NULL AND nickname != '' 
    GROUP BY nickname 
    ORDER BY cnt DESC 
    LIMIT 30
""")
for i, (name, cnt) in enumerate(cur.fetchall(), 1):
    print(f'  {i:2d}. {name}: {cnt} 个视频')

print()

official_media = [
    '新华社', '央视', '人民日报', '环球', '中国日报', '光明日报', '中新网',
    '央视频', '央广', '小央', '看看新闻', '澎湃', '界面', '新京报', '南方',
    '凤凰', 'CGTN', 'China', '观察者网', '环球网', '闪电新闻', '齐鲁',
    '四川观察', '潇湘晨报', '极目新闻', '大象新闻', '河南都市', '江西都市',
    '湖北发布', '海峡', '台海', '中青', '工人日报', '农民日报', '解放军',
    '参考消息', '环球人物', '国际在线', '中国网', '中国青年报'
]
official_count = 0
self_media_count = 0
cur.execute('SELECT nickname FROM douyin_aweme WHERE nickname IS NOT NULL')
all_n = [r[0] for r in cur.fetchall()]
for n in all_n:
    if any(m in (n or '') for m in official_media):
        official_count += 1
    else:
        self_media_count += 1
print(f'=== 发布者类型 ===')
print(f'  官方/主流媒体: {official_count} ({official_count*100//max(len(all_n),1)}%)')
print(f'  自媒体/个人: {self_media_count} ({self_media_count*100//max(len(all_n),1)}%)')

print()
print('=== 关键词视频分布（TOP 20） ===')
cur.execute("""
    SELECT keyword, COUNT(*) as cnt 
    FROM douyin_aweme 
    WHERE keyword IS NOT NULL AND keyword != '' 
    GROUP BY keyword 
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
    t = (title or '')[:40]
    print(f'  [{nick or "未知"}] {t}... (赞{likes} 评{comments})')

conn.close()
