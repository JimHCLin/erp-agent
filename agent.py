#這個程式是給使用者手動輸入問題用的
from dotenv import load_dotenv
import anthropic
import httpx
import json
import chromadb
from chromadb.utils import embedding_functions
#######
load_dotenv()
client = anthropic.Anthropic()

# 打開已經建好的 SOP 向量資料庫（用 get，不重建）
emb = embedding_functions.SentenceTransformerEmbeddingFunction(
    model_name="BAAI/bge-small-zh-v1.5")
sop_col = chromadb.PersistentClient(path="sop_db").get_collection("sop", embedding_function=emb)

def search_sop(query, n=3):
    r = sop_col.query(query_texts=[query], n_results=n)
    results = []
    for doc, meta in zip(r["documents"][0], r["metadatas"][0]):
        results.append({"source": meta["source"], "section": meta["section"], "text": doc})
    return {"query": query, "results": results}

MODEL = "claude-haiku-5-5"
API = "http://127.0.0.1:8000"
API_KEY = "pc-key-123"        # 以「生管」身分查詢
MAX_TURNS = 8                 # 最多跑幾輪，避免無限迴圈

SYSTEM = """你是工廠的生管助理，負責回答工單、物料、庫存、採購相關問題。
規則：
1. 所有數字都必須來自工具查詢結果，不可自行推測。
2. 回答時標出資料來源，例如 [WO-1023]、[PO-551]。
3. 查不到的資料就明說查不到。
4. 與生管無關的問題，回覆：此問題不在服務範圍內。
5. 「下週」指從明天起算的 7 天。
6. 評估某張工單的缺料風險時，要一併考慮交期更早、尚未完工的工單會先用掉的料。
7. 只要使用者問「怎麼處理」「怎麼辦」「要通報誰」，或你打算提出任何處理建議，都必須呼叫 search_sop 查詢 SOP。
   先查 ERP 確認問題原因（例如缺料、供應商延遲），再用原因當關鍵字查 SOP，例如「缺料 處理順序」。
   第一次查不到相關規定時，換關鍵字再查一次；查過兩次仍沒有，才能說 SOP 沒有規定。
   建議必須標出 SOP 編號；SOP 沒寫的做法不要自行建議。
8.一律使用繁體中文回答。
今天日期是 2026-11-23。"""

# ---------- 工具說明書：6 個工具 ----------
TOOLS = [
    {
        "name": "get_work_order",
        "description": "查詢一張工單：生產的成品料號、數量、交期、狀態。",
        "input_schema": {"type": "object",
            "properties": {"wo_no": {"type": "string", "description": "工單號，例如 WO-1023"}},
            "required": ["wo_no"]},
    },
    {
        "name": "get_bom",
        "description": "查詢成品的物料清單：由哪些零件組成、每組各需要幾個。",
        "input_schema": {"type": "object",
            "properties": {"item_no": {"type": "string", "description": "成品料號，例如 BRK-A"}},
            "required": ["item_no"]},
    },
    {
        "name": "get_inventory",
        "description": "查詢一個料號的現有庫存（on_hand）與每日平均用量（daily_usage）。",
        "input_schema": {"type": "object",
            "properties": {"item_no": {"type": "string", "description": "料號，例如 M6、PLT-1"}},
            "required": ["item_no"]},
    },
    {
        "name": "get_purchase_orders",
        "description": "查詢某料號的所有採購單：數量、供應商、原訂到貨日、目前預計到貨日、狀態。",
        "input_schema": {"type": "object",
            "properties": {"item_no": {"type": "string", "description": "料號，例如 M6"}},
            "required": ["item_no"]},
    },
    {
        "name": "list_work_orders",
        "description": "列出交期在某段期間內的所有工單，包含成品料號、數量、交期、狀態。不知道工單號時，用這個工具找工單。",
        "input_schema": {"type": "object",
            "properties": {
                "due_from": {"type": "string", "description": "交期起日，格式 YYYY-MM-DD，例如 2026-11-24"},
                "due_to":   {"type": "string", "description": "交期迄日，格式 YYYY-MM-DD，例如 2026-11-30"},
            },
            "required": ["due_from", "due_to"]},
    },
    {
    "name": "search_sop",
    "description": "搜尋公司 SOP（缺料處理、供應商延遲通報、急單插單），回傳最相關的段落原文與出處。提出任何處理建議前，必須先用這個工具查規定。",
    "input_schema": {"type": "object",
        "properties": {"query": {"type": "string",
            "description": "要查的主題，用中文描述，例如「缺料 處理順序」「供應商延遲 通報」"}},
        "required": ["query"]},
},
]

# ---------- 呼叫 API ----------
def call_api(path, params=None):
    r = httpx.get(API + path, params=params, headers={"x-api-key": API_KEY})
    if r.status_code != 200:
        return {"error": r.json().get("detail", f"HTTP {r.status_code}")}
    return r.json()

# ---------- 第一道把關：工具白名單 ----------
def run_tool(name, args):
    if name == "get_work_order":
        return call_api(f"/work-orders/{args['wo_no']}")
    if name == "get_bom":
        return call_api(f"/bom/{args['item_no']}")
    if name == "get_inventory":
        return call_api(f"/inventory/{args['item_no']}")
    if name == "get_purchase_orders":
        return call_api("/purchase-orders", {"item_no": args["item_no"]})
    if name == "list_work_orders":
        return call_api("/work-orders", {"due_from": args["due_from"], "due_to": args["due_to"]})
    if name == "search_sop":
        return search_sop(args["query"])
    return {"error": f"不允許的工具 {name}"}


# ---------- Agent 迴圈 ----------
#def ask(question):
#def ask(question, trace=None):
#def ask(question, trace=None, verbose=True):
def ask(question, trace=None, verbose=True, steps=None):
    messages = [{"role": "user", "content": question}]

    for turn in range(1, MAX_TURNS + 1):
        resp = client.messages.create(
            model=MODEL, max_tokens=5000, system=SYSTEM, tools=TOOLS, messages=messages)
        messages.append({"role": "assistant", "content": resp.content})

        # 不再要求工具 → 這就是最終回答
        if resp.stop_reason != "tool_use":
            return "".join(b.text for b in resp.content if b.type == "text")

        # 執行這一輪所有的工具請求
        results = []
        for b in resp.content:
            if b.type == "tool_use":
                result = run_tool(b.name, b.input)
                if trace is not None:
                    trace.append(b.name)
                if verbose:
                    print(f"  [第 {turn} 輪] {b.name}({b.input}) → {json.dumps(result, ensure_ascii=False)}")
                if steps is not None:
                    steps.append({"tool": b.name, "input": b.input, "result": result})                    
                #print(f"  [第 {turn} 輪] {b.name}({b.input}) → {json.dumps(result, ensure_ascii=False)}")
                results.append({
                    "type": "tool_result",
                    "tool_use_id": b.id,
                    "content": json.dumps(result, ensure_ascii=False),
                    "is_error": "error" in result,
                })
        messages.append({"role": "user", "content": results})

    return "超過最多查詢輪數，請把問題問得更具體。"


# ---------- 主程式 ----------
if __name__ == "__main__":
    while True:
        q = input("\n請輸入問題（exit 離開）：")
        if q.strip().lower() == "exit":
            break
        print("\n回答：", ask(q))
