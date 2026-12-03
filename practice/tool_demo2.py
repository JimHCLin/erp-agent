from dotenv import load_dotenv
import anthropic
import json

load_dotenv()
client = anthropic.Anthropic()
MODEL = "claude-haiku-5-5"
SYSTEM = "你是 ERP 庫存助理。只回答庫存相關問題，其他問題一律回覆：此問題不在服務範圍內。"

# ---------- 顯示用的小工具 ----------
def to_plain(x):
    """把 Claude 回傳的物件轉成一般資料，才能印出來"""
    if hasattr(x, "model_dump"):
        return x.model_dump(exclude_none=True)
    if isinstance(x, list):
        return [to_plain(i) for i in x]
    if isinstance(x, dict):
        return {k: to_plain(v) for k, v in x.items()}
    return x

def show(title, data):
    print(f"\n===== {title} =====")
    print(json.dumps(to_plain(data), ensure_ascii=False, indent=2))

# ---------- 假的 ERP 資料與查詢函式 ----------
INVENTORY = {"M6": 1200, "M8": 0, "M10": 350}

def get_inventory(item):
    #get_inventory("M6")
    #get_inventory 真正拿到的是 value，也就是 "M6"
    if item not in INVENTORY:
        return {"error": f"查無料號 {item}"}
    return {"item": item, "qty": INVENTORY[item]}

#下面 tools 變數名稱，可改名字
# key都不能改名字  ,唯一例外是 properties 底下的參數名稱（例如 item
#key（冒號左邊）大多是規定好的，value（冒號右邊）是你自己填的。
#唯一的例外：properties 底下的參數名稱，是你自己取的
tools = [{
    "name": "get_inventory",
    "description": "查詢某個料號目前的庫存數量，單位是支。",
    "input_schema": {
        "type": "object",
        "properties": {"item": {"type": "string",
            "description": "料號，大寫英文加數字，不含品名，例如 M6、M10"}},
        "required": ["item"],
    },
}]

# ---------- 1. 使用者 → 程式 ----------
question = input("請輸入問題：")
show("① 使用者 → 程式：問題", question)

messages = [{"role": "user", "content": question}]

# ---------- 2. 程式 → Claude（第 1 次）----------
show("② 程式 → Claude：第 1 次送出的 messages", messages)
resp = client.messages.create(model=MODEL, max_tokens=500,system=SYSTEM, tools=tools, messages=messages)

# ---------- 3. Claude → 程式 ----------
show("③ Claude → 程式：第 1 次回應", resp.content)
print("stop_reason:", resp.stop_reason)
#"type": "tool_use" 是 API 規定的固定格式,只要 Claude 決定用工具，回應的區塊就一定是這個 type，裡面也一定有 id、name、input 這幾個欄位，
#所以你的程式可以放心用 b.type == "tool_use" 來判斷

#tool_use 的內容:這是 Claude 回傳給你的，你不用寫，只要會讀


#1.給claude tools 之後，Claude 自己判斷需不需要用工具
#2.✅ 需要的話，它會回傳 tool_use
#3.程式的tool_block收到 tool_use的回傳數值後,程式可以自己決定要步要執行get_inventory
##########
if resp.stop_reason != "tool_use":
    print("\nClaude 沒有要求用工具，直接回答了。")
else:
    tool_block = next(b for b in resp.content if b.type == "tool_use")
    #my_request = next(b for b in resp.content if b.type == "tool_use")

    # ---------- 4. 程式 → 資料庫（自己執行函式）----------
    show("④ 程式 → 資料庫：執行查詢", {"函式": tool_block.name, "參數": tool_block.input})
    #tool_block.input            # {"item": "M6"}   ← 整個字典
    #tool_block.input["item"]    # "M6"             ← item 的值
    '''
    1.key "item" 是固定的：由你在 tools 的 input_schema 裡定義。你寫了 "properties": {"item": ...}，Claude 就只能用 item 這個名字。
    2.value "M6" 由 Claude 填：它從使用者的問題裡挑出料號，依照 description 整理好再填進去。
    '''
    result = get_inventory(**tool_block.input)
    show("⑤ 資料庫 → 程式：查詢結果 result", result)

    # ---------- 5. 把結果加進對話 ----------
    messages.append({"role": "assistant", "content": resp.content})  # assistant = Claude
    messages.append({"role": "user", "content": [{
        "type": "tool_result",         # #  左右都不能改
        "tool_use_id": tool_block.id,   #  tool_block可改  其他不行
        "content": json.dumps(result, ensure_ascii=False),  # 我寫的  函式查詢的結果放進 content
    }]})
    

    #"tool_use_id": my_request.id     # 變數名改了，.id 和 "tool_use_id" 不變
    #"content": "M6 庫存 1200 支"  

    # ---------- 6. 程式 → Claude（第 2 次）----------
    show("⑥ 程式 → Claude：第 2 次送出的 messages（含答案）", messages)
    resp2 = client.messages.create(model=MODEL, max_tokens=500, system=SYSTEM,tools=tools, messages=messages)

    # ---------- 7. Claude → 程式 → 使用者 ----------
    show("⑦ Claude → 程式：第 2 次回應", resp2.content)
    print("stop_reason:", resp2.stop_reason)
    print("\n⑧ 程式 → 使用者：", resp2.content[0].text)
