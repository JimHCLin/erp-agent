from dotenv import load_dotenv
import anthropic
import json

load_dotenv()
client = anthropic.Anthropic()

# 1. 假的 ERP 庫存資料
INVENTORY = {"M6": 1200, "M8": 0, "M10": 350}

def get_inventory(item):
    #claude 根本看不到 INVENTORY 字典
    if item not in INVENTORY:
        return {"error": f"查無料號 {item}"}
    return {"item": item, "qty": INVENTORY[item]}

# 2. 告訴 Claude 有哪些工具可以用 ,像.h檔案  claude只看的到tool

#工具的 description(查詢某個料號...)：告訴 Claude「什麼時候用這個工具」
tools = [{
    "name": "get_inventory",
    "description": "查詢某個料號目前的庫存數量，單位是支。",
    "input_schema": {
        "type": "object",
        "properties": {"item": {"type": "string", "description": "料號，，大寫英文加數字，不含品名，例如 M6、M10"}},
        "required": ["item"],
    },
}]
#"description": "料號，大寫英文加數字，不含品名，例如 M6、M10" 是
#告訴 Claude 要從使用者的問題裡挑出什麼、整理成什麼格式，填進 item 這個欄位。

messages = [{"role": "user", "content": "M6 螺絲還有多少庫存？"}] # 使用者要問的對話內容

# 3. 第一次呼叫：Claude 決定要不要用工具
#resp 就是 Claude 回應回來的資料，resp.content 是裡面的回答內容
resp = client.messages.create(
    model="claude-haiku-5-5", max_tokens=500, tools=tools, messages=messages)
print(f"resp content:{resp.content}")
print("第一次 stop_reason:", resp.stop_reason)

# 4. 找出 Claude 的工具請求，由「你的程式」真正執行
tool_block = next(b for b in resp.content if b.type == "tool_use")
print("Claude 想呼叫:", tool_block.name, tool_block.input)
result = get_inventory(**tool_block.input)
print("程式查到:", result)

# 5. 把 Claude 的請求和查詢結果加回對話紀錄
messages.append({"role": "assistant", "content": resp.content})
messages.append({"role": "user", "content": [{
    "type": "tool_result",
    "tool_use_id": tool_block.id,
    "content": json.dumps(result, ensure_ascii=False),
}]})

# 6. 第二次呼叫：Claude 根據查到的結果回答
resp2 = client.messages.create(
    model="claude-haiku-5-5", max_tokens=500, tools=tools, messages=messages)
print("第二次 stop_reason:", resp2.stop_reason)
print("最終回答:", resp2.content[0].text)
