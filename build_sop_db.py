# ============================================================
# build_sop_db.py：把 SOP 文件切段、轉向量、存進向量資料庫
#
# 分工：
#   【Python】讀檔案、切段、整理資料
#   【bge】   BAAI/bge-small-zh-v1.5，把中文轉成向量（翻譯員）
#   【Chroma】向量資料庫，存向量 + 原文，並找出最接近的段落（倉庫 + 搜尋）
# ============================================================

import chromadb                                   # 【Chroma】向量資料庫套件
from chromadb.utils import embedding_functions    # 【Chroma】用來把 bge 接進 Chroma 的工具
from pathlib import Path                          # 【Python】處理檔案路徑的工具


# ------------------------------------------------------------
# 1. 準備 embedding 模型
# ------------------------------------------------------------
# 【bge】指定用哪個模型把文字轉向量
#        第一次執行會自動從網路下載（約 100 MB），之後直接用
#        在你的電腦上執行，不用 API key、不花錢
emb = embedding_functions.SentenceTransformerEmbeddingFunction(
    model_name="BAAI/bge-small-zh-v1.5")


# ------------------------------------------------------------
# 2. 建立向量資料庫
# ------------------------------------------------------------
# 【Chroma】在 erp-agent 裡建一個 sop_db 資料夾存資料
#          Persistent = 永久保存，程式關掉資料還在（類似 erp.db）
client = chromadb.PersistentClient(path="sop_db")

# 【Chroma】如果已經有名為 sop 的集合，先刪掉，避免重跑時資料重複
#          第一次執行時集合不存在，刪除會出錯，所以用 try 包起來、出錯就略過
try:
    client.delete_collection("sop")
except Exception:
    pass

# 【Chroma】建立一個叫 sop 的集合（類似 SQL 的一張表）
# 【bge】  embedding_function=emb：把 bge 交給 Chroma
#          之後 Chroma 存資料、查資料時，都會自動叫 bge 轉向量
col = client.create_collection("sop", embedding_function=emb)


# ------------------------------------------------------------
# 3. 讀取 SOP 並切段（這一整段都是【Python】，還沒用到 bge 和 Chroma）
# ------------------------------------------------------------
ids, docs, metas = [], [], []    # 三個空清單：編號、原文、出處資訊

# 找出 sop 資料夾裡所有 .md 檔，每次取一個放進 f（此時 f 只是路徑，還沒打開）
for f in Path("sop").glob("*.md"):

    # 打開檔案，把整份內容讀成文字；utf-8 確保中文不會變亂碼
    text = f.read_text(encoding="utf-8")

    # 取文件標題：第 0 行「# 缺料處理 SOP（SOP-01）」→ 去掉「# 」→「缺料處理 SOP（SOP-01）」
    title = text.splitlines()[0].lstrip("# ").strip()

    # 用「換行 + ## 」把全文切開，[1:] 丟掉第 0 塊（文件標題），剩下每個 ## 小節
    sections = text.split("\n## ")[1:]

    # 一節一節處理；enumerate 同時給編號 i（0、1、2）和內容 sec
    for i, sec in enumerate(sections):

        # 每節的第一行是小標題，例如「2. 處理順序」
        heading = sec.splitlines()[0].strip()

        # 組出要存的段落：開頭加「文件名稱｜小標題」，接上小標題以下的內文
        # 讓每段都帶著出處，之後 Claude 才能標註 [SOP-01]
        body = f"{title}｜{heading}\n" + "\n".join(sec.splitlines()[1:]).strip()

        ids.append(f"{f.stem}-{i}")    # 編號：檔名（不含 .md）+ 第幾節，例如「缺料處理SOP-1」
        docs.append(body)              # 原文：之後交給 Claude 閱讀的內容
        metas.append({"source": title, "section": heading})   # 出處：用來顯示來源


# ------------------------------------------------------------
# 4. 存進向量資料庫
# ------------------------------------------------------------
# 【Chroma】收到 9 段原文
# 【bge】  Chroma 自動把每段原文交給 bge，轉成向量
# 【Chroma】把「編號 + 向量 + 原文 + 出處」一起存進 sop_db
col.add(ids=ids, documents=docs, metadatas=metas)
print(f"共存入 {len(ids)} 段")


# ------------------------------------------------------------
# 5. 測試檢索
# ------------------------------------------------------------
for q in ["缺料時應該怎麼處理？", "供應商延遲很多天要通報誰？"]:

    # 【bge】  Chroma 自動把問題交給 bge，轉成向量
    # 【Chroma】計算問題向量跟 9 段向量的距離，挑出最近的 2 段（n_results=2）
    r = col.query(query_texts=[q], n_results=2)

    print(f"\n問題：{q}")

    # 【Python】把結果印出來
    #   r["metadatas"][0]：最近 2 段的出處（[0] 是因為一次可查多個問題，取第一個問題的結果）
    #   r["distances"][0]：最近 2 段的距離，數字越小代表意思越接近
    #   zip：把出處和距離一對一配好，一起取出
    for meta, dist in zip(r["metadatas"][0], r["distances"][0]):
        print(f"  距離 {dist:.3f}｜{meta['source']} / {meta['section']}")
