from fastapi import FastAPI, HTTPException, Header, Depends, Request
import sqlite3
import logging

app = FastAPI(title="ERP 唯讀 API")

# ---------- 金鑰與角色（練習用；正式環境應放在 .env）----------
API_KEYS = {
    "pc-key-123":  "生管",
    "buy-key-456": "採購",
}

# ---------- 稽核紀錄：寫進 audit.log ----------
logging.basicConfig(
    filename="audit.log", level=logging.INFO, encoding="utf-8",
    format="%(asctime)s | %(message)s",
)

# ---------- 第二道把關：每次呼叫都先經過這裡 ----------
def check_key(request: Request, x_api_key: str | None = Header(None)):
    path = request.url.path + ("?" + request.url.query if request.url.query else "")
    if x_api_key is None:
        logging.info(f"拒絕 | 未帶金鑰 | {path}")
        raise HTTPException(status_code=401, detail="缺少 API key")
    role = API_KEYS.get(x_api_key)
    if role is None:
        logging.info(f"拒絕 | 金鑰錯誤 | {path}")
        raise HTTPException(status_code=401, detail="API key 錯誤")
    logging.info(f"允許 | {role} | {path}")
    return role

def query(sql, params=()):
    conn = sqlite3.connect("erp.db")
    conn.row_factory = sqlite3.Row
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]

# ---------- 四個唯讀端點：每個都加上 Depends(check_key) ----------
@app.get("/work-orders/{wo_no}")
def get_work_order(wo_no: str, role: str = Depends(check_key)):
    rows = query("SELECT * FROM work_orders WHERE wo_no = ?", (wo_no,))
    if not rows:
        raise HTTPException(status_code=404, detail=f"查無工單 {wo_no}")
    return rows[0]

@app.get("/work-orders")
def list_work_orders(due_from: str, due_to: str, role: str = Depends(check_key)):
    rows = query(
        "SELECT * FROM work_orders WHERE due_date BETWEEN ? AND ? ORDER BY due_date",
        (due_from, due_to))
    return {"due_from": due_from, "due_to": due_to, "work_orders": rows}

@app.get("/bom/{item_no}")
def get_bom(item_no: str, role: str = Depends(check_key)):
    rows = query("SELECT component_item, qty_per FROM bom WHERE parent_item = ?", (item_no,))
    if not rows:
        raise HTTPException(status_code=404, detail=f"查無 {item_no} 的 BOM")
    return {"item_no": item_no, "components": rows}

@app.get("/inventory/{item_no}")
def get_inventory(item_no: str, role: str = Depends(check_key)):
    rows = query("SELECT * FROM inventory WHERE item_no = ?", (item_no,))
    if not rows:
        raise HTTPException(status_code=404, detail=f"查無 {item_no} 的庫存紀錄")
    return rows[0]

@app.get("/purchase-orders")
def get_purchase_orders(item_no: str, role: str = Depends(check_key)):
    rows = query("""
        SELECT po.*, s.name AS supplier_name
        FROM purchase_orders po
        JOIN suppliers s ON po.supplier_id = s.supplier_id
        WHERE po.item_no = ?
    """, (item_no,))
    #print(f"get_purchase_orders rows:{rows}")
    ##
    if role != "採購":                     # 不是採購部門
        for r in rows:
            r.pop("unit_price", None)      # 刪掉單價欄位
    ##
    return {"item_no": item_no, "purchase_orders": rows}
