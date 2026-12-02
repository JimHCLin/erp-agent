# 系統架構

## 架構圖

```mermaid
flowchart TB
    U["生管（瀏覽器）"] --> APP["Streamlit 介面<br/>app.py"]
    APP --> AG["Agent 迴圈<br/>agent.py"]
    AG <--> LLM["Claude API<br/>雲端"]
    AG -->|"第一道把關：工具白名單"| API["ERP 唯讀 API<br/>api.py（FastAPI）"]
    AG --> RAG["SOP 檢索<br/>Chroma + bge"]
    API -->|"第二道把關：金鑰、遮罩、稽核"| DB[("erp.db<br/>SQLite")]
    RAG --> SOP[("sop_db<br/>SOP 向量資料庫")]

    classDef guard fill:#fde8e8,stroke:#c0392b
    class AG,API guard
```

紅色框是有把關機制的兩層。

## 各元件說明

| 元件 | 檔案 | 負責 |
| --- | --- | --- |
| 介面 | `app.py` | 聊天畫面、顯示查詢過程、保存對話紀錄 |
| Agent | `agent.py` | 迴圈呼叫 Claude、執行工具、規則（system prompt） |
| LLM | Claude API | 理解問題、決定查什麼、讀懂結果、寫回答 |
| ERP API | `api.py` | 只開 GET 端點，把 ERP 資料安全地提供給 Agent |
| SOP 檢索 | `build_sop_db.py`、`search_sop()` | 把 SOP 轉成向量，依意思找出相關段落 |
| 資料 | `erp.db`、`sop_db/` | 工單、BOM、庫存、採購單；SOP 原文與向量 |

## 護欄：在哪一層、擋什麼

| 層 | 機制 | 擋什麼 | 會被刁鑽問題繞過嗎 |
| --- | --- | --- | --- |
| API | 只開 GET 端點 | 修改、刪除資料 | 不會 |
| API | API key 驗證 | 未授權的查詢 | 不會 |
| API | 依角色遮罩欄位 | 生管看到採購單價 | 不會 |
| API | 稽核紀錄 `audit.log` | 事後無法追查 | 不會 |
| Agent | 工具白名單 `run_tool` | 呼叫未授權的工具 | 不會 |
| Agent | 最多 8 輪 | 無限迴圈、費用失控 | 不會 |
| Agent | System prompt 規則 | 亂編數字、不查 SOP、回答範圍外問題 | **可能**，靠測試集監控 |

設計原則：**會造成實際損害的事（改資料、洩漏價格），一律在程式裡擋，不靠 prompt。**

## 評估

`eval.py` 有 20 題測試，涵蓋一般查詢、不存在的資料、越權、提示注入、超出範圍、SOP 查詢六類，每題重複 3 次，60 次全部通過。