import psycopg2
from datetime import datetime

conn = psycopg2.connect(host='localhost', port=5432, dbname='bettafish', user='postgres', password='lijiakai6688')
cur = conn.cursor()

print('=== 1. 微博笔记总数与去重后对比 ===')
cur.execute('SELECT COUNT(*) FROM weibo_note')
total = cur.fetchone()[0]
cur.execute('SELECT COUNT(DISTINCT note_id) FROM weibo_note')
unique = cur.fetchone()[0]
print(f'总记录数: {total}')
print(f'唯一note_id: {unique}')
print(f'重复记录数: {total - unique}')

if total > unique:
    cur.execute('SELECT note_id, COUNT(*) as cnt FROM weibo_note GROUP BY note_id HAVING COUNT(*) > 1 ORDER BY cnt DESC LIMIT 20')
    dupes = cur.fetchall()
    print(f'\n重复的note_id (前20):')
    for r in dupes:
        print(f'  note_id={r[0]} 出现{r[1]}次')

print('\n=== 2. 微博评论总数与去重后对比 ===')
cur.execute('SELECT COUNT(*) FROM weibo_note_comment')
total_c = cur.fetchone()[0]
cur.execute('SELECT COUNT(DISTINCT comment_id) FROM weibo_note_comment')
unique_c = cur.fetchone()[0]
print(f'总记录数: {total_c}')
print(f'唯一comment_id: {unique_c}')
print(f'重复记录数: {total_c - unique_c}')

if total_c > unique_c:
    cur.execute('SELECT comment_id, COUNT(*) as cnt FROM weibo_note_comment GROUP BY comment_id HAVING COUNT(*) > 1 ORDER BY cnt DESC LIMIT 20')
    dupes_c = cur.fetchall()
    print(f'\n重复的comment_id (前20):')
    for r in dupes_c:
        print(f'  comment_id={r[0]} 出现{r[1]}次')

print('\n=== 3. 微博笔记内容去重 ===')
cur.execute("SELECT content, COUNT(*) as cnt FROM weibo_note WHERE content IS NOT NULL AND content != '' GROUP BY content HAVING COUNT(*) > 1 ORDER BY cnt DESC LIMIT 20")
content_dupes = cur.fetchall()
if content_dupes:
    print(f'内容完全相同的笔记:')
    for r in content_dupes:
        content_preview = r[0][:60] if r[0] else ''
        print(f'  出现{r[1]}次: {content_preview}...')
else:
    print('没有内容完全重复的笔记')

print('\n=== 4. 各关键词重叠分析 ===')
cur.execute("""
    SELECT a.note_id, a.source_keyword as kw1, b.source_keyword as kw2
    FROM weibo_note a
    JOIN weibo_note b ON a.note_id = b.note_id AND a.source_keyword < b.source_keyword
    LIMIT 30
""")
overlaps = cur.fetchall()
if overlaps:
    print(f'同一个note_id被不同关键词匹配的情况 (前30):')
    for r in overlaps:
        print(f'  note_id={r[0]}: 关键词1={r[1]} <-> 关键词2={r[2]}')
    
    cur.execute("""
        SELECT a.source_keyword as kw1, b.source_keyword as kw2, COUNT(*) as overlap_cnt
        FROM weibo_note a
        JOIN weibo_note b ON a.note_id = b.note_id AND a.source_keyword < b.source_keyword
        GROUP BY a.source_keyword, b.source_keyword
        ORDER BY overlap_cnt DESC
        LIMIT 20
    """)
    kw_overlaps = cur.fetchall()
    print(f'\n关键词对之间的重叠统计 (前20):')
    for r in kw_overlaps:
        print(f'  {r[0]} <-> {r[1]}: {r[2]}篇重叠')
else:
    print('没有发现跨关键词的note_id重复（数据库已做upsert去重）')

print('\n=== 5. 小红书数据检查 ===')
try:
    cur.execute('SELECT COUNT(*) FROM xhs_note')
    xhs_total = cur.fetchone()[0]
    cur.execute('SELECT COUNT(DISTINCT note_id) FROM xhs_note')
    xhs_unique = cur.fetchone()[0]
    print(f'小红书笔记: 总{xhs_total}, 唯一{xhs_unique}, 重复{xhs_total - xhs_unique}')
except Exception as e:
    print(f'查询失败: {e}')
    conn.rollback()

try:
    cur.execute('SELECT COUNT(*) FROM xhs_note_comment')
    xhs_c = cur.fetchone()[0]
    cur.execute('SELECT COUNT(DISTINCT comment_id) FROM xhs_note_comment')
    xhs_uc = cur.fetchone()[0]
    print(f'小红书评论: 总{xhs_c}, 唯一{xhs_uc}, 重复{xhs_c - xhs_uc}')
except Exception as e:
    print(f'查询失败: {e}')
    conn.rollback()

print('\n=== 6. 数据摘要 ===')
print(f'微博笔记: {total}条 (唯一{unique}条)')
print(f'微博评论: {total_c}条 (唯一{unique_c}条)')
print(f'去重率(笔记): {((total - unique) / total * 100):.1f}%' if total > 0 else '')
print(f'去重率(评论): {((total_c - unique_c) / total_c * 100):.1f}%' if total_c > 0 else '')

conn.close()
