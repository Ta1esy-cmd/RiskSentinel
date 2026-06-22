import psycopg2
conn = psycopg2.connect(host='localhost', port=5432, dbname='bettafish', user='postgres', password='lijiakai6688')
cur = conn.cursor()

alter_sqls = [
    "ALTER TABLE douyin_aweme ALTER COLUMN aweme_id TYPE VARCHAR(255)",
    "ALTER TABLE douyin_aweme_comment ALTER COLUMN comment_id TYPE VARCHAR(255)",
    "ALTER TABLE douyin_aweme_comment ALTER COLUMN aweme_id TYPE VARCHAR(255)",
]

for sql in alter_sqls:
    try:
        cur.execute(sql)
        print(f"OK: {sql}")
    except Exception as e:
        print(f"SKIP: {sql} -> {e}")

conn.commit()
conn.close()
print("Done")
