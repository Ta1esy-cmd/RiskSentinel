import psycopg2
from datetime import datetime

conn = psycopg2.connect(host='localhost', port=5432, dbname='bettafish', user='postgres', password='lijiakai6688')
cur = conn.cursor()

cur.execute('SELECT COUNT(*) FROM weibo_note')
notes = cur.fetchone()[0]
cur.execute('SELECT COUNT(*) FROM weibo_note_comment')
comments = cur.fetchone()[0]

now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
print(f'[{now}]')
print(f'weibo_note: {notes} (新增: {notes - 99})')
print(f'weibo_comment: {comments} (新增: {comments - 649})')
print(f'总计新增: {(notes - 99) + (comments - 649)}')

print('\n最新5条笔记:')
cur.execute("SELECT note_id, content, create_date_time, source_keyword FROM weibo_note ORDER BY add_ts DESC LIMIT 5")
rows = cur.fetchall()
for r in rows:
    content = r[1][:50] if r[1] else '(无内容)'
    kw = r[3] if r[3] else ''
    print(f'  [{r[2]}] kw={kw} | {content}')

print('\n最新5条评论:')
cur.execute("SELECT comment_id, content, create_date_time FROM weibo_note_comment ORDER BY add_ts DESC LIMIT 5")
rows = cur.fetchall()
for r in rows:
    content = r[1][:50] if r[1] else '(无内容)'
    print(f'  [{r[2]}] {content}')

print('\n关键词分布:')
cur.execute("SELECT source_keyword, COUNT(*) as cnt FROM weibo_note WHERE source_keyword IS NOT NULL GROUP BY source_keyword ORDER BY cnt DESC LIMIT 15")
rows = cur.fetchall()
for r in rows:
    print(f'  {r[0]}: {r[1]}条')

conn.close()
