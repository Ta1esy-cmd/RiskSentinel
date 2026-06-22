import psycopg2
conn = psycopg2.connect(host='localhost', port=5432, dbname='bettafish', user='postgres', password='lijiakai6688')
cur = conn.cursor()
cur.execute("SELECT tablename FROM pg_tables WHERE schemaname='public'")
tables = [r[0] for r in cur.fetchall()]
print("所有表:")
for t in tables:
    cur.execute(f'SELECT COUNT(*) FROM "{t}"')
    c = cur.fetchone()[0]
    if c > 0:
        print(f"  {t}: {c} 条")
    else:
        print(f"  {t}: 0 条")
conn.close()
