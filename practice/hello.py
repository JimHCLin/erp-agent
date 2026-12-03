from dotenv import load_dotenv   # 載入讀取 .env 的工具
import anthropic                 # 載入 Claude 的官方套件

load_dotenv()                    # 讀 .env，把金鑰放進環境變數
client = anthropic.Anthropic()   # 建立連線物件，自動帶上金鑰

resp = client.messages.create(   # 送出一次請求，回傳結果存進 resp
    model="claude-haiku-5-5",    # 用哪個模型
    max_tokens=1000,              # 回答最多 300 個 token
    system="你是製造業生管助理，用繁體中文簡短回答一句話，不超過 30 字，不用 Markdown。",  # 角色與規則
    messages=[{"role": "user", "content": "什麼是 BOM？"}],  # 對話內容
)

print(f"回答文字:{resp.content[0].text}")      # 印出回答文字
print(f"這次用了多少 token:{resp.usage}")                # 印出這次用了多少 token
print(f"停下原因:{resp.stop_reason}")
