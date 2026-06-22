import psycopg2
conn = psycopg2.connect(host='localhost', port=5432, dbname='bettafish', user='postgres', password='lijiakai6688')
cur = conn.cursor()

for table in ['douyin_aweme', 'douyin_aweme_comment']:
    print(f"\n=== {table} ===")
    cur.execute(f"SELECT column_name, data_type FROM information_schema.columns WHERE table_name='{table}' ORDER BY ordinal_position")
    for r in cur.fetchall():
        print(f"  {r[0]}: {r[1]}")

conn.close()
