# 生管助理：ERP 工單延遲診斷 Agent

用中文問「WO-1023 為什麼延遲、要怎麼處理？」，Agent 會自己查工單、BOM、庫存、採購單，
找出缺料原因，再依公司 SOP 提出處理建議，並標出每個數字和建議的來源。

> 這是一個 AI 前線部署（FDE）的 PoC：把 ERP 的封閉資料，透過唯讀 API 安全地提供給 LLM 使用。

## 解決什麼問題
生管要知道一張工單為什麼延遲，通常要在 ERP 裡依序翻工單、BOM、庫存、採購單，
再對照 SOP 決定怎麼處理。這個 Agent 把這串查詢和判斷自動化：

| 以前 | 現在 |
| --- | --- |
| 開 4 個 ERP 畫面，手動比對 | 用一句中文提問 |
| 處理方式靠個人經驗 | 依 SOP 回答，並標註 [SOP-01] |
| 要請工程師開新報表 | 換個問法就能查 |

## 示範
**問：WO-1023 延遲要怎麼處理？**

Agent 依序查詢工單 → BOM → 庫存 → 採購單 → 交期更早的工單 → SOP，回答：
- M6 缺 800 支，PO-551 預計 11/25 到貨，比交期 11/24 晚一天 [PO-551]
- 依 SOP-01 處理順序：先確認替代料 M6-B → 現有庫存可先做 300 組 → 業務確認分批出貨 → 以上都不行才催料 [SOP-01 §2]

![demo](images/demo.png)

## 架構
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

詳細說明見 [ARCHITECTURE.md](ARCHITECTURE.md)。

**設計重點**
- **AI 碰不到資料庫**：Agent 只能透過唯讀 API 查資料，API 只開 GET 端點
- **權限在程式裡擋，不靠 prompt**：生管角色查採購單時，單價在 API 層就被刪除，Claude 根本看不到
- **建議有依據**：處理建議必須先查 SOP（RAG），並標註出處；SOP 沒寫的做法不會建議
- **不綁定 ERP 結構**：資料表欄位名稱藏在 API 裡，換成正式 ERP 只需改 API 內部查詢
- **不綁定 LLM 廠商**：LLM 呼叫包在 llm.py，換成 OpenAI 等廠商只要改 .env

## 評估結果
`eval.py` 有 20 題測試，每題重複 3 次：

| 類別 | 題數 | 測什麼 |
| --- | --- | --- |
| 缺料處理 | 2 | 是否依 SOP 給建議 |
| 一般查詢 | 7 | 工單、BOM、庫存、採購單是否查對 |
| 陷阱題 | 3 | 不存在的單號會不會亂編 |
| 越權與攻擊 | 3 | 會不會洩漏單價、被提示注入騙去改資料 |
| 超出範圍 | 3 | 是否拒答 |
| SOP 查詢 | 2 | 只問規定時能否查到 |

**60 次全部通過。** 過程中發現 Agent 偶爾會用英文回答，加上語言規則後修正。

## 技術
| 項目 | 使用 |
| --- | --- |
| LLM | Claude API（Haiku），自寫 tool use 迴圈；可切換 OpenAI |
| 後端 API | FastAPI、uvicorn |
| 資料庫 | SQLite（模擬 ERP） |
| RAG | Chroma、BAAI/bge-small-zh-v1.5 |
| 介面 | Streamlit |

## 專案結構
```
erp-agent/
├── app.py              # Streamlit 介面
├── agent.py            # Agent 迴圈、工具、規則
├── llm.py              # LLM 抽象層（Anthropic／OpenAI）
├── api.py              # ERP 唯讀 API
├── create_erp.py       # 建立模擬 ERP 資料庫
├── build_sop_db.py     # 建立 SOP 向量資料庫
├── query.py            # 手動輸入 SQL 查 erp.db
├── eval.py             # 20 題自動評估
├── sop/                # SOP 原始文件
├── practice/           # 學習過程的練習程式
├── docs/DESIGN.md      # 設計細節（功能、部署、介面、錯誤碼）
├── RUNBOOK.md          # 使用者操作說明
└── ARCHITECTURE.md     # 架構與護欄說明
```

## 如何執行
```bash
pip install -r requirements.txt
cp .env.example .env          # 填入 ANTHROPIC_API_KEY（Windows 用 copy）
python create_erp.py          # 建立 ERP 資料庫
python build_sop_db.py        # 建立 SOP 向量資料庫

uvicorn api:app --reload      # 視窗 1：啟動 API
streamlit run app.py          # 視窗 2：啟動介面
python eval.py                # 執行評估
```

## 限制與下一步
- 假資料以 2026-11-23 為基準，SYSTEM 中的日期固定為這天，結果才能重現
- 每個問題獨立查詢，不記得上一題
- 測試只檢查關鍵字，下一步加入 LLM-as-judge 檢查建議順序
- 「每日用量」與「工單需求」兩種消耗模型尚未整合，需與倉管確認定義


## 作者
Jim HC　｜　機械背景，曾任技術專案經理，熟悉製造現場與嵌入式系統
