import psycopg2
from datetime import datetime

conn = psycopg2.connect(host='localhost', port=5432, dbname='bettafish', user='postgres', password='lijiakai6688')
cur = conn.cursor()
cur.execute('SELECT COUNT(*) FROM weibo_note')
notes = cur.fetchone()[0]
cur.execute('SELECT COUNT(*) FROM weibo_note_comment')
comments = cur.fetchone()[0]
now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
print(f'[{now}] CRAWL_START')
print(f'weibo_note_before: {notes}')
print(f'weibo_comment_before: {comments}')
conn.close()
