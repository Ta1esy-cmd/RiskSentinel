import sqlite3, os, shutil, tempfile

chrome_cookie_path = os.path.expanduser(r'~\AppData\Local\Google\Chrome\User Data\Default\Cookies')
tmp_cookie = os.path.join(tempfile.gettempdir(), 'chrome_cookies_tmp')

if os.path.exists(chrome_cookie_path):
    shutil.copy2(chrome_cookie_path, tmp_cookie)
    conn = sqlite3.connect(tmp_cookie)
    cur = conn.cursor()
    cur.execute("SELECT name, encrypted_value, value FROM cookies WHERE host_key LIKE '%baidu.com%' AND name IN ('BDUSS','STOKEN','PTOKEN','BAIDUID','BDORZ')")
    rows = cur.fetchall()
    print('Found Baidu cookies:')
    for name, enc_val, val in rows:
        display = val if val else '[encrypted]'
        print(f'  {name}: {display[:30]}...' if len(display) > 30 else f'  {name}: {display}')
    conn.close()
    os.remove(tmp_cookie)
else:
    print('Chrome cookie file not found at:', chrome_cookie_path)
