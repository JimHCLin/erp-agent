import sqlite3

conn = sqlite3.connect("erp.db")
print("輸入 SQL 查詢，輸入 exit 離開")

while True:
    sql = input("\nSQL> ")
    if sql.strip().lower() == "exit":
        break
    try:
        cur = conn.execute(sql)
        cols = [d[0] for d in cur.description]
        print(" | ".join(cols))
        for row in cur.fetchall():
            print(" | ".join(str(v) for v in row))
    except Exception as e:
        print("錯誤:", e)
