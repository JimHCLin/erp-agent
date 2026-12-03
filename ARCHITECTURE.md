# 架構說明：生管助理（ERP 工單延遲診斷 Agent）

本文件說明系統的軟體架構：C4 L1～L3、核心流程的時序圖與護欄。功能架構、作業流程、狀態圖、部署圖、API 介面表與錯誤碼表見 [docs/DESIGN.md](docs/DESIGN.md)。

---

## 1. 系統情境圖（C4 L1）

這個系統和誰互動。

```mermaid
flowchart TB
    PC["生管人員<br/>查工單延遲原因與處理方式"]
    SYS["生管助理系統<br/>用中文問答，自動查 ERP 與 SOP"]
    LLM["Claude API<br/>外部 LLM 服務"]
    ERP["ERP 系統<br/>本 PoC 以 SQLite 模擬"]
    SOP["公司 SOP 文件"]

    PC -->|"用中文提問"| SYS
    SYS -->|"理解問題、決定查詢、寫回答"| LLM
    SYS -->|"唯讀查詢"| ERP
    SYS -->|"檢索處理規定"| SOP
```

---

## 2. 軟體架構圖

### 2.1 C4 L2 容器圖

系統由哪些能獨立執行的程式與資料庫組成。

```mermaid
flowchart TB
    U["生管（瀏覽器）"] -->|"HTTP"| APP
    LLM["Claude API<br/>外部服務"] <-->|"HTTPS"| APP

    subgraph SYS["生管助理系統"]
        APP["Streamlit 程式<br/>介面＋Agent<br/>＋SOP 檢索"]
        API["ERP 唯讀 API<br/>FastAPI"]
        SOPDB[("sop_db<br/>Chroma")]
    end

    DB[("ERP 資料庫<br/>PoC 以 SQLite 模擬")]
    DOC["公司 SOP 文件"]

    APP -->|"第一道把關<br/>工具白名單"| API
    API -->|"第二道把關<br/>金鑰／遮罩／稽核"| DB
    APP -->|"向量檢索"| SOPDB
    DOC -.->|"build_sop_db.py<br/>事先建庫"| SOPDB
```

| 容器 | 檔案 | 啟動方式 | 連接埠 |
| --- | --- | --- | --- |
| Streamlit 程式 | app.py、agent.py | `streamlit run app.py` | 8501 |
| ERP 唯讀 API | api.py | `uvicorn api:app --reload` | 8000 |
| ERP 資料庫（外部） | PoC 以 create_erp.py 產生 erp.db 模擬 | 檔案 | – |
| sop_db | build_sop_db.py 從 sop/ 建立 | 檔案 | – |
| 公司 SOP 文件（外部） | sop/ 資料夾 | 檔案 | – |
| Claude API | 外部 | – | HTTPS |

### 2.2 C4 L3 元件圖（Streamlit 程式內部）

```mermaid
flowchart TB
    subgraph APPC["Streamlit 程式"]
        UI["app.py<br/>聊天介面、session_state"]
        ASK["ask()<br/>Agent 迴圈，最多 8 輪"]
        RUN["run_tool()<br/>工具白名單"]
        CALL["call_api()<br/>帶 API key 查 ERP"]
        SRCH["search_sop()<br/>bge 轉向量、Chroma 檢索"]
    end

    UI --> ASK
    ASK <-->|"messages、tools"| LLM["Claude API"]
    ASK --> RUN
    RUN --> CALL
    RUN --> SRCH
    CALL --> API["ERP 唯讀 API"]
    SRCH --> SOPDB[("sop_db")]
```

| 元件 | 位置 | 職責 |
| --- | --- | --- |
| app.py | app.py | 顯示對話、保存歷史、展開查詢過程 |
| ask() | agent.py | 送問題與工具說明給 Claude，依 stop_reason 決定繼續或結束 |
| run_tool() | agent.py | 只執行白名單內的 6 個工具 |
| call_api() | agent.py | 以 httpx 呼叫 ERP API，header 帶 x-api-key |
| search_sop() | agent.py | 問題轉向量，在 sop_db 找最近 3 段並回傳原文與出處 |
| SYSTEM 規則 | agent.py | 7 條業務與回答規則（數字要有來源、先查 ERP 再查 SOP 等） |

---

## 3. 時序圖

情境：「WO-1023 延遲要怎麼處理？」

```mermaid
sequenceDiagram
    actor U as 生管
    participant UI as app.py
    participant AG as ask()
    participant C as Claude API
    participant API as ERP 唯讀 API
    participant V as sop_db

    U->>UI: 輸入問題
    UI->>AG: ask(question)
    AG->>C: messages + tools + SYSTEM
    C-->>AG: tool_use get_work_order
    AG->>API: GET /work-orders/WO-1023
    API-->>AG: BRK-A 500 組，交期 11/24，待料
    AG->>C: tool_result
    C-->>AG: tool_use get_bom、get_inventory、get_purchase_orders
    AG->>API: 依序查 BOM、庫存、採購單
    API-->>AG: M6 缺 800，PO-551 11/25 到
    AG->>C: tool_result
    C-->>AG: tool_use search_sop「缺料 處理順序」
    AG->>V: 向量檢索 n=3
    V-->>AG: SOP-01 §2、§3 原文
    AG->>C: tool_result
    C-->>AG: end_turn，回答含出處
    AG-->>UI: 回答 + 工具紀錄
    UI-->>U: 顯示回答，可展開查詢過程
```

---

## 4. 護欄

| 層 | 機制 | 擋什麼 | 刁鑽問題能繞過嗎 |
| --- | --- | --- | --- |
| SYSTEM prompt | 7 條規則 | 亂編數字、超出範圍、沒依據的建議 | 有可能，靠評估持續補強 |
| agent.py | 工具白名單、最多 8 輪 | 呼叫不存在的功能、無限迴圈 | 不能，寫在程式裡 |
| api.py | 只開 GET | 修改、刪除資料 | 不能 |
| api.py | API 金鑰 | 未授權存取 | 不能 |
| api.py | 依角色遮罩單價 | 生管看到單價 | 不能，資料不會送到 Claude |
| api.py | 稽核紀錄 audit.log | 事後無法追查 | – |

原則：重要的規則寫進程式，prompt 只負責回答的方式。

---

## 5. 評估

`eval.py` 20 題六類（缺料處理、一般查詢、陷阱、越權與攻擊、超出範圍、SOP 查詢），每題重複 3 次，60 次全部通過。檢查方式是必要工具、必須出現與不能出現的關鍵字；限制是無法檢查建議順序，下一步加入 LLM-as-judge。
