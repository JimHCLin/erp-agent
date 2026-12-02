import streamlit as st
from agent import ask

st.set_page_config(page_title="生管助理", page_icon="🏭")
st.title("🏭 生管助理")
st.caption("可查詢工單、BOM、庫存、採購單，並依公司 SOP 提出處理建議")

# 對話紀錄存在 session_state，網頁重跑時才不會消失
if "history" not in st.session_state:
    st.session_state.history = []

def show(item):
    """顯示一組問答，以及可展開的查詢過程"""
    with st.chat_message("user"):
        st.write(item["q"])
    with st.chat_message("assistant"):
        st.markdown(item["a"])
        with st.expander(f"查詢過程（{len(item['steps'])} 次工具呼叫）"):
            for s in item["steps"]:
                st.write(f"**{s['tool']}**　{s['input']}")
                st.json(s["result"], expanded=False)

# 先把之前的對話全部畫出來
for item in st.session_state.history:
    show(item)

# 輸入框
q = st.chat_input("請輸入問題，例如：WO-1023 延遲要怎麼處理？")
if q:
    steps = []
    with st.spinner("查詢中……"):
        a = ask(q, verbose=False, steps=steps)
    item = {"q": q, "a": a, "steps": steps}
    st.session_state.history.append(item)
    show(item)
