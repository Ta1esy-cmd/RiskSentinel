import psycopg2
conn = psycopg2.connect(host='localhost', port=5432, dbname='bettafish', user='postgres', password='lijiakai6688')
cur = conn.cursor()

tables = [
    ('weibo_note', '微博笔记'),
    ('weibo_note_comment', '微博评论'),
    ('xhs_note', '小红书笔记'),
    ('xhs_note_comment', '小红书评论'),
    ('douyin_note', '抖音笔记'),
    ('douyin_note_comment', '抖音评论'),
    ('bilibili_note', 'B站笔记'),
    ('bilibili_note_comment', 'B站评论'),
    ('kuaishou_note', '快手笔记'),
    ('kuaishou_note_comment', '快手评论'),
    ('tieba_note', '贴吧笔记'),
    ('tieba_comment', '贴吧评论'),
    ('zhihu_note', '知乎笔记'),
    ('zhihu_comment', '知乎评论'),
]

print('=== 各平台数据统计 ===')
total_notes = 0
total_comments = 0
for table_name, display_name in tables:
    try:
        cur.execute(f'SELECT COUNT(*) FROM {table_name}')
        count = cur.fetchone()[0]
        print(f'{display_name} ({table_name}): {count} 条')
        if 'comment' not in table_name:
            total_notes += count
        else:
            total_comments += count
    except Exception as e:
        print(f'{display_name} ({table_name}): 查询失败')
        conn.rollback()

print(f'\n总计笔记: {total_notes} 条')
print(f'总计评论: {total_comments} 条')
print(f'总计: {total_notes + total_comments} 条')

print('\n=== 微博最新10条笔记 ===')
try:
    cur.execute("SELECT note_id, content, create_date_time, source_keyword FROM weibo_note ORDER BY create_time DESC LIMIT 10")
    rows = cur.fetchall()
    for r in rows:
        content = r[1][:60] if r[1] else '(无内容)'
        print(f'  [{r[2]}] {content}')
except Exception as e:
    print(f'查询失败: {e}')
    conn.rollback()

print('\n=== 微博最新10条评论 ===')
try:
    cur.execute("SELECT comment_id, content, create_date_time FROM weibo_note_comment ORDER BY create_time DESC LIMIT 10")
    rows = cur.fetchall()
    for r in rows:
        content = r[1][:60] if r[1] else '(无内容)'
        print(f'  [{r[2]}] {content}')
except Exception as e:
    print(f'查询失败: {e}')
    conn.rollback()

print('\n=== 微博笔记关键词分布 ===')
try:
    cur.execute("SELECT source_keyword, COUNT(*) as cnt FROM weibo_note GROUP BY source_keyword ORDER BY cnt DESC")
    rows = cur.fetchall()
    for r in rows:
        print(f'  关键词: {r[0]} -> {r[1]} 条')
except Exception as e:
    print(f'查询失败: {e}')
    conn.rollback()

print('\n=== 爬取任务状态 ===')
try:
    cur.execute("SELECT task_id, platform, status, total_crawled FROM crawling_tasks ORDER BY task_id DESC LIMIT 20")
    rows = cur.fetchall()
    for r in rows:
        print(f'  任务:{r[0]} 平台:{r[1]} 状态:{r[2]} 爬取数:{r[3]}')
except Exception as e:
    print(f'查询失败: {e}')
    conn.rollback()

conn.close()
