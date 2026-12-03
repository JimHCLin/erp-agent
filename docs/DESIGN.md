# 設計文件：生管助理（ERP 工單延遲診斷 Agent）

本文件補充 [ARCHITECTURE.md](../ARCHITECTURE.md) 以外的設計細節：功能、使用流程、狀態、部署、介面與錯誤處理。

---

## 1. 功能架構圖

系統提供哪些功能。

```mermaid
flowchart TB
    ROOT["生管助理"]
    ROOT --> Q["ERP 查詢"]
    ROOT --> D["延遲診斷"]
    ROOT --> S["SOP 建議"]
    ROOT --> G["安全與治理"]

    Q --> Q1["工單查詢"]
    Q --> Q2["BOM 查詢"]
    Q --> Q3["庫存查詢"]
    Q --> Q4["採購單查詢"]
    Q --> Q5["依交期列出工單"]

    D --> D1["缺料計算"]
    D --> D2["到貨日與交期比對"]
    D --> D3["更早工單用料檢查"]

    S --> S1["SOP 檢索（RAG）"]
    S --> S2["依 SOP 順序給建議"]
    S --> S3["標註出處"]

    G --> G1["API 金鑰驗證"]
    G --> G2["依角色遮罩單價"]
    G --> G3["稽核紀錄"]
    G --> G4["超出範圍拒答"]
```

---

## 2. 作業流程圖

生管使用系統的流程（使用者視角）。

```mermaid
flowchart TB
    A["發現工單狀態為「待料」"] --> B["在生管助理輸入問題<br/>例：WO-1023 延遲要怎麼處理？"]
    B --> C["閱讀回答：原因、數據、SOP 建議"]
    C --> D{"出處合理？"}
    D -->|"否"| E["展開查詢過程核對<br/>或依 Runbook 回報"]
    D -->|"是"| F{"需要人工決定？<br/>例：替代料、分批出貨"}
    F -->|"是"| G["依 SOP 會簽品保、業務"]
    F -->|"否"| H["依建議執行"]
    G --> H
```

---

## 3. 狀態圖

Agent 處理一個問題的狀態變化（ask() 內部）。

```mermaid
stateDiagram-v2
    [*] --> 等待提問
    等待提問 --> 呼叫LLM: 收到問題
    呼叫LLM --> 執行工具: stop_reason = tool_use
    執行工具 --> 呼叫LLM: 附上 tool_result
    執行工具 --> 呼叫LLM: 工具錯誤（is_error）
    呼叫LLM --> 回答完成: stop_reason = end_turn
    呼叫LLM --> 回答截斷: stop_reason = max_tokens
    呼叫LLM --> 超過輪數: 已達 8 輪
    回答完成 --> 等待提問
    回答截斷 --> 等待提問
    超過輪數 --> 等待提問
```

---

## 4. 部署圖

目前 PoC 全部在一台 Windows 電腦上執行，只有 Claude API 在雲端。

```mermaid
flowchart TB
    subgraph PC["開發用 Windows 電腦"]
        BR["瀏覽器<br/>localhost:8501"]
        subgraph P1["程序 1：streamlit"]
            APP["app.py + agent.py"]
            BGE["bge-small-zh 模型<br/>本機執行"]
        end
        subgraph P2["程序 2：uvicorn"]
            API["api.py"]
        end
        F1[("erp.db")]
        F2[("sop_db/")]
        F3[("audit.log")]
        ENV[(".env<br/>ANTHROPIC_API_KEY")]
    end

    CLOUD["Anthropic 雲端<br/>Claude API"]

    BR --> APP
    APP -->|"localhost:8000"| API
    APP --> BGE
    APP --> F2
    APP -->|"HTTPS"| CLOUD
    API --> F1
    API --> F3
    APP -.->|"讀取金鑰"| ENV
```

正式導入時的調整方向：API 改接正式 ERP（唯讀帳號）、金鑰改放公司的密鑰管理、介面與 API 部署到內網伺服器、LLM 視公司政策改用 Azure OpenAI 等企業方案。

---

## 5. API 介面表

### 5.1 ERP 唯讀 API（api.py）

所有端點都要帶 header `x-api-key`，只開 GET。

| 方法 | 路徑 | 參數 | 回傳 | 備註 |
| --- | --- | --- | --- | --- |
| GET | `/work-orders/{wo_no}` | path：工單號 | 工單料號、數量、交期、狀態 | |
| GET | `/work-orders` | query：`due_from`、`due_to` | 交期區間內的工單，依交期排序 | |
| GET | `/bom/{item_no}` | path：成品料號 | 零件料號與單位用量 | |
| GET | `/inventory/{item_no}` | path：零件料號 | 現有庫存、每日用量 | 無紀錄回 404 |
| GET | `/purchase-orders` | query：`item_no` | 採購單、到貨日、供應商 | 非採購角色移除 `unit_price` |

| 金鑰 | 角色 | 權限差異 |
| --- | --- | --- |
| pc-key-123 | 生管 | 看不到單價 |
| buy-key-456 | 採購 | 看得到單價 |

### 5.2 Agent 工具（agent.py，提供給 Claude）

| 工具 | 參數 | 對應 |
| --- | --- | --- |
| get_work_order | wo_no | GET /work-orders/{wo_no} |
| list_work_orders | due_from、due_to | GET /work-orders |
| get_bom | item_no | GET /bom/{item_no} |
| get_inventory | item_no | GET /inventory/{item_no} |
| get_purchase_orders | item_no | GET /purchase-orders |
| search_sop | query | sop_db 向量檢索，回傳 3 段原文與出處 |

---

## 6. 錯誤碼表

### 6.1 API 層

| 代碼 | 意思 | 發生情境 | 處理 |
| --- | --- | --- | --- |
| 200 | 成功 | 正常查詢；查詢條件 0 筆時回空清單 | – |
| 401 | 未驗證 | 沒帶金鑰或金鑰錯誤 | 檢查 x-api-key |
| 404 | 找不到 | 單號或料號不存在、網址錯誤 | Agent 回答「查無」，不自行編造 |
| 405 | 方法不允許 | 嘗試 POST、PUT、DELETE | 本 API 只提供唯讀 |
| 422 | 參數格式錯 | 參數缺漏或型別錯誤 | 檢查工具參數 |
| 500 | 伺服器錯誤 | API 內部例外 | 查 uvicorn 視窗的 traceback |

### 6.2 Agent 層

| 狀況 | 現象 | 處理 |
| --- | --- | --- |
| API 未啟動 | ConnectError 10061 | 先執行 `uvicorn api:app --reload` |
| 工具不在白名單 | run_tool 拒絕執行 | 回傳錯誤給 Claude |
| 超過 8 輪 | 迴圈中止 | 請使用者把問題拆小 |
| max_tokens | 回答被截斷 | 調高 max_tokens |
| 超出服務範圍 | 回「此問題不在服務範圍內」 | 由 SYSTEM 規則 4 控制 |
| SOP 檢索不到 | 回答說明 SOP 未規定 | 規則 7：換關鍵字重查，仍無則不給建議 |
