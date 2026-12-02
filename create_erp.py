import sqlite3

conn = sqlite3.connect("erp.db")   # 建立（或打開）資料庫檔案 erp.db
cur = conn.cursor()

# ---------- 建立六張表（先刪除舊的，方便重跑）----------
cur.executescript("""
DROP TABLE IF EXISTS items;
DROP TABLE IF EXISTS bom;
DROP TABLE IF EXISTS inventory;
DROP TABLE IF EXISTS work_orders;
DROP TABLE IF EXISTS purchase_orders;
DROP TABLE IF EXISTS suppliers;

CREATE TABLE items (
    item_no   TEXT PRIMARY KEY,   -- 料號
    name      TEXT,               -- 品名
    unit      TEXT,               -- 單位
    category  TEXT                -- 成品 / 零件
);

CREATE TABLE bom (
    parent_item     TEXT,         -- 成品料號
    component_item  TEXT,         -- 零件料號
    qty_per         INTEGER       -- 每個成品需要幾個
);

CREATE TABLE inventory (
    item_no      TEXT PRIMARY KEY,
    on_hand      INTEGER,         -- 現有庫存
    daily_usage  INTEGER          -- 每日平均用量
);

CREATE TABLE work_orders (
    wo_no     TEXT PRIMARY KEY,   -- 工單號
    item_no   TEXT,               -- 生產的成品料號
    qty       INTEGER,            -- 生產數量
    due_date  TEXT,               -- 交期
    status    TEXT                -- 已完工 / 待料 / 待生產
);

CREATE TABLE purchase_orders (
    po_no         TEXT PRIMARY KEY,  -- 採購單號
    item_no       TEXT,              -- 採購的料號
    qty           INTEGER,
    unit_price    REAL,              -- 單價（新增
    supplier_id   TEXT,              -- 供應商代號
    original_eta  TEXT,              -- 原訂到貨日
    eta           TEXT,              -- 目前預計到貨日
    status        TEXT
);

CREATE TABLE suppliers (
    supplier_id     TEXT PRIMARY KEY,
    name            TEXT,
    lead_time_days  INTEGER          -- 交貨天數
);
""")

# ---------- 放入假資料 ----------
cur.executemany("INSERT INTO items VALUES (?,?,?,?)", [
    ("BRK-A", "支架組 A", "組", "成品"),
    ("BRK-B", "支架組 B", "組", "成品"),
    ("M6",    "M6 螺絲",  "支", "零件"),
    ("M8",    "M8 螺絲",  "支", "零件"),
    ("M10",   "M10 螺絲", "支", "零件"),
    ("PLT-1", "板件 1",   "片", "零件"),
    ("PLT-2", "板件 2",   "片", "零件"),
])

cur.executemany("INSERT INTO bom VALUES (?,?,?)", [
    ("BRK-A", "M6", 4), ("BRK-A", "M8", 2), ("BRK-A", "PLT-1", 1),
    ("BRK-B", "M10", 4), ("BRK-B", "M6", 2), ("BRK-B", "PLT-2", 1),
])

cur.executemany("INSERT INTO inventory VALUES (?,?,?)", [
    ("M6",    1200, 300),
    ("M8",    5000, 200),
    ("M10",    350, 100),
    ("PLT-1",  800, 100),
    # 故意不放 PLT-2：練習 LEFT JOIN 時會用到
])

cur.executemany("INSERT INTO work_orders VALUES (?,?,?,?,?)", [
    ("WO-1021", "BRK-A", 100, "2026-11-22", "已完工"),
    ("WO-1023", "BRK-A", 500, "2026-11-24", "待料"),
    ("WO-1024", "BRK-B", 200, "2026-11-26", "待料"),
    ("WO-1025", "BRK-A", 150, "2026-12-01", "待生產"),
])

cur.executemany("INSERT INTO purchase_orders VALUES (?,?,?,?,?,?,?,?)", [
    ("PO-551", "M6",    2000, 0.8,  "S01", "2026-11-25", "2026-11-25", "已下單"),
    ("PO-552", "M10",   1000, 1.5,  "S02", "2026-11-20", "2026-12-05", "延誤"),
    ("PO-553", "PLT-2",  300, 25.0, "S03", "2026-11-23", "2026-11-23", "已下單"),
])

cur.executemany("INSERT INTO suppliers VALUES (?,?,?)", [
    ("S01", "大成五金", 14),
    ("S02", "永興螺絲", 21),
    ("S03", "華立鈑金", 7),
])

conn.commit()   # 存檔，沒有這行資料不會寫進去

# ---------- 印出每張表的筆數，確認成功 ----------
for t in ["items", "bom", "inventory", "work_orders", "purchase_orders", "suppliers"]:
    n = cur.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
    print(f"{t}: {n} 筆")

conn.close()
