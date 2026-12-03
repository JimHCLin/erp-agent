"""
llm.py：LLM 抽象層（像 STM32 的 HAL）

ask() 只認得這裡定義的「統一格式」，不知道底下是哪一家廠商。
換廠商只要改 .env 的 LLM_PROVIDER 和 LLM_MODEL。

統一格式
--------
對話紀錄 messages（list）裡每一筆是下面三種之一：
    {"role": "user", "content": "問題文字"}
    {"role": "assistant", "text": "回答文字", "tool_calls": [{"id", "name", "input"}]}
    {"role": "tool", "tool_call_id": "...", "content": "結果文字", "is_error": False}

工具說明書 tools：沿用 agent.py 的 TOOLS（name、description、input_schema）。

chat() 回傳：
    {"text": "回答文字", "tool_calls": [{"id", "name", "input"}], "stop": "tool" | "end" | "length"}
"""

import json
import os


class AnthropicLLM:
    def __init__(self, model):
        import anthropic
        self.client = anthropic.Anthropic()  # 從環境變數讀 ANTHROPIC_API_KEY
        self.model = model

    def chat(self, system, messages, tools, max_tokens=5000):
        # 1. 統一格式 → Anthropic 格式
        msgs = []
        for m in messages:
            if m["role"] == "user":
                msgs.append({"role": "user", "content": m["content"]})

            elif m["role"] == "assistant":
                content = []
                if m.get("text"):
                    content.append({"type": "text", "text": m["text"]})
                for c in m.get("tool_calls", []):
                    content.append({"type": "tool_use", "id": c["id"],
                                    "name": c["name"], "input": c["input"]})
                msgs.append({"role": "assistant", "content": content})

            elif m["role"] == "tool":
                block = {"type": "tool_result", "tool_use_id": m["tool_call_id"],
                         "content": m["content"]}
                if m.get("is_error"):
                    block["is_error"] = True
                # Anthropic 規定：同一輪的多個 tool_result 要放在同一則 user 訊息
                if msgs and msgs[-1]["role"] == "user" and isinstance(msgs[-1]["content"], list):
                    msgs[-1]["content"].append(block)
                else:
                    msgs.append({"role": "user", "content": [block]})

        # 2. 送出請求
        resp = self.client.messages.create(
            model=self.model, max_tokens=max_tokens,
            system=system, tools=tools, messages=msgs,
        )

        # 3. Anthropic 回應 → 統一格式
        text = "".join(b.text for b in resp.content if b.type == "text")
        calls = [{"id": b.id, "name": b.name, "input": b.input}
                 for b in resp.content if b.type == "tool_use"]
        stop = {"tool_use": "tool", "end_turn": "end",
                "max_tokens": "length"}.get(resp.stop_reason, "end")
        return {"text": text, "tool_calls": calls, "stop": stop}


class OpenAILLM:
    def __init__(self, model):
        from openai import OpenAI
        self.client = OpenAI()  # 從環境變數讀 OPENAI_API_KEY
        self.model = model

    def chat(self, system, messages, tools, max_tokens=5000):
        # 1. 統一格式 → OpenAI 格式（system 是一則訊息，不是獨立參數）
        msgs = [{"role": "system", "content": system}]
        for m in messages:
            if m["role"] == "user":
                msgs.append({"role": "user", "content": m["content"]})

            elif m["role"] == "assistant":
                d = {"role": "assistant", "content": m.get("text") or None}
                if m.get("tool_calls"):
                    d["tool_calls"] = [
                        {"id": c["id"], "type": "function",
                         "function": {"name": c["name"],
                                      "arguments": json.dumps(c["input"], ensure_ascii=False)}}
                        for c in m["tool_calls"]
                    ]
                msgs.append(d)

            elif m["role"] == "tool":
                # OpenAI 沒有 is_error 欄位，錯誤內容直接放在 content
                msgs.append({"role": "tool", "tool_call_id": m["tool_call_id"],
                             "content": m["content"]})

        # 工具說明書：input_schema 改名為 parameters，外面再包一層 function
        oa_tools = [{"type": "function",
                     "function": {"name": t["name"], "description": t["description"],
                                  "parameters": t["input_schema"]}}
                    for t in tools]

        # 2. 送出請求
        resp = self.client.chat.completions.create(
            model=self.model, max_completion_tokens=max_tokens,
            messages=msgs, tools=oa_tools,
        )

        # 3. OpenAI 回應 → 統一格式（參數是 JSON 字串，要 json.loads）
        choice = resp.choices[0]
        msg = choice.message
        calls = [{"id": c.id, "name": c.function.name,
                  "input": json.loads(c.function.arguments)}
                 for c in (msg.tool_calls or [])]
        stop = {"tool_calls": "tool", "stop": "end",
                "length": "length"}.get(choice.finish_reason, "end")
        return {"text": msg.content or "", "tool_calls": calls, "stop": stop}


def get_llm():
    """依 .env 的 LLM_PROVIDER 決定用哪一家。"""
    provider = os.getenv("LLM_PROVIDER", "anthropic")
    model = os.getenv("LLM_MODEL")

    if provider == "anthropic":
        return AnthropicLLM(model or "claude-haiku-5-5")
    if provider == "openai":
        if not model:
            raise ValueError("使用 openai 時，請在 .env 設定 LLM_MODEL")
        return OpenAILLM(model)
    raise ValueError(f"不支援的 LLM_PROVIDER：{provider}")
