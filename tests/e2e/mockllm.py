"""Локальный мок OpenAI-совместимого API для e2e-проверки ai-service."""
import json
from fastapi import FastAPI, Request

app = FastAPI()
CALLS = []

@app.post("/v1/chat/completions")
async def completions(req: Request):
    body = await req.json()
    CALLS.append(body)
    msgs = body.get("messages", [])
    system = " ".join(m["content"] for m in msgs if m["role"] == "system")
    user = msgs[-1]["content"] if msgs else ""
    if "JSON" in system or "json" in system or body.get("response_format"):
        content = json.dumps({"type": "create_task", "title": "Позвонить бухгалтеру", "due_date": "2026-10-10"}, ensure_ascii=False)
    else:
        content = f"**Ответ ассистента** на: {user[:80]}"
    return {"id": "x", "object": "chat.completion", "model": body.get("model"),
            "choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}

@app.get("/calls")
async def calls():
    return CALLS
