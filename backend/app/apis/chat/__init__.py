import os
from typing import List, Literal, Optional
from fastapi import APIRouter
from pydantic import BaseModel, Field
import requests

router = APIRouter(prefix="/ai")

# --------- Models ---------
Role = Literal["user", "assistant"]

class ChatMessage(BaseModel):
    role: Role = Field(description="Message role: user or assistant")
    content: str = Field(description="Plain text content of the message")

class ChatRequest(BaseModel):
    messages: List[ChatMessage] = Field(description="Full chat history to ground the reply")
    session_id: Optional[str] = Field(default=None, description="Optional client session id")

class ChatResponse(BaseModel):
    text: str
    model_used: Optional[str] = None
    session_id: Optional[str] = None

# --------- Helpers ---------

PREFERRED_MODELS = [
    "models/gemini-2.5-flash",        # stable flash model (price-performance)
    "models/gemini-2.5-pro",          # stable flagship reasoning model
]


SYSTEM_INSTRUCTION = (
    "You are InvestMate, an educational AI for investment learning. "
    "Always include a short, clear explanation. Avoid giving financial advice; "
    "add a brief educational disclaimer where appropriate. Keep replies concise and actionable."
)


def _list_gemini_models(api_key: str) -> List[str]:
    try:
        list_url = f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}"
        r = requests.get(list_url, timeout=10)
        if r.status_code != 200:
            return []
        data = r.json() or {}
        names = [m.get("name") or m.get("displayName") for m in data.get("models", [])]
        # Filter out embedding and non-chat models
        filtered = [n for n in names if n and ("gemini" in n) and ("embed" not in n) and ("embedding" not in n)]
        return filtered
    except Exception:
        return []


def _candidate_models(api_key: str) -> List[str]:
    available = _list_gemini_models(api_key)
    # Keep only those present and preserve priority from PREFERRED_MODELS
    prioritized = [m for m in PREFERRED_MODELS if m in available]
    # Add any remaining available models as fallbacks
    for m in available:
        if m not in prioritized:
            prioritized.append(m)
    # If nothing found, use a safe default
    if not prioritized:
        prioritized = ["models/gemini-2.5-flash"]
    return prioritized


def _to_gemini_contents(messages: List[ChatMessage]):
    contents = []
    # System instruction as the first turn
    contents.append({"role": "user", "parts": [{"text": SYSTEM_INSTRUCTION}]})
    for m in messages:
        role = "user" if m.role == "user" else "model"
        contents.append({
            "role": role,
            "parts": [{"text": m.content[:6000]}],  # keep payload small
        })
    return contents


# --------- Endpoint ---------
@router.post("/chat", response_model=ChatResponse)
def chat(body: ChatRequest) -> ChatResponse:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        return ChatResponse(text="Gemini API key is not configured.", model_used=None, session_id=body.session_id)

    candidates = _candidate_models(api_key)
    payload = {
        "contents": _to_gemini_contents(body.messages),
    }

    last_error: Optional[str] = None
    for model in candidates:
        url = f"https://generativelanguage.googleapis.com/v1beta/{model}:generateContent?key={api_key}"
        try:
            resp = requests.post(url, json=payload, timeout=20)
            if resp.status_code != 200:
                last_error = f"HTTP {resp.status_code}"
                continue
            data = resp.json() or {}
            # Parse first candidate text
            text: Optional[str] = None
            try:
                cands = data.get("candidates") or []
                if cands:
                    parts = ((cands[0] or {}).get("content") or {}).get("parts") or []
                    if parts and isinstance(parts, list):
                        text = "".join(p.get("text", "") for p in parts if isinstance(p, dict))
            except Exception:
                text = None
            if text:
                text += "\n\nNote: Educational content only — not financial advice."
                return ChatResponse(text=text, model_used=model, session_id=body.session_id)
            else:
                last_error = "Empty response"
        except Exception as e:
            last_error = str(e)[:200]
            continue

    # If all candidates failed
    fallback_text = "I couldn't generate a response just now. Please try again in a moment."
    if last_error:
        fallback_text += f" (Last error: {last_error})"
    return ChatResponse(text=fallback_text, model_used=candidates[0] if candidates else None, session_id=body.session_id)
