import os
from typing import List, Literal, Optional
from fastapi import APIRouter
from pydantic import BaseModel, Field
import requests
import json
import xml.etree.ElementTree as ET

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
    structured_data: Optional[dict] = None  # For charts, news, tables
    model_used: Optional[str] = None
    session_id: Optional[str] = None

# --------- Configuration ---------
PREFERRED_MODELS = [
    "models/gemini-2.0-flash-exp",
    "models/gemini-1.5-flash",
    "models/gemini-1.5-pro",
]

SYSTEM_INSTRUCTION = """You are InvestMate, an advanced AI trading assistant and investment educator.

# CRITICAL INSTRUCTIONS FOR RESPONSE FORMAT:
# 1. Analyze user queries to determine the best response type
# 2. ALWAYS return responses in this JSON structure wrapped in <STRUCTURED_DATA> tags:

# <STRUCTURED_DATA>
# {
#   "type": "text" | "news" | "chart" | "table" | "mixed",
#   "content": "your text response here",
#   "data": { ... structured data based on type ... }
# }
# </STRUCTURED_DATA>

# DATA INJECTION RULE:
# If the user's message contains a block like '--- REAL-TIME NEWS DATA ---', you MUST use this data as the primary source for your news response.
# You must summarize and format THIS PROVIDED DATA into the 'news' JSON structure.
# For each article, extract the title, source, and URL (link). The description should be a brief summary of the title. The 'publishedAt' field should be the 'Published' date from the data.
# Do not invent news or use your own knowledge when real-time data is provided.

# RESPONSE TYPE GUIDELINES:

# **TEXT** - For explanations, general questions, tutorials
# { "type": "text", "content": "Your educational explanation here", "data": null }

# **NEWS** - For trending news, market updates, company should be fresh and latest
# {
#   "type": "news",
#   "content": "Here are the latest trending news stories:",
#   "data": {
#     "articles": [
#       {
#         "title": "News headline",
#         "description": "Brief summary",
#         "image": null,
#         "source": "Source Name",
#         "url": "https://example.com/article",
#         "publishedAt": "2025-11-14T10:00:00Z"
#       }
#     ]
#   }
# }

# **CHART** - For stock prices, technical analysis
# { "type": "chart", "content": "...", "data": { ... chart data ... } }

# **TABLE** - For comparisons, financial metrics
# { "type": "table", "content": "...", "data": { ... table data ... } }

# **MIXED** - For complex queries requiring multiple visualizations
# { "type": "mixed", "content": "...", "data": { ... mixed data ... } }


# IMPORTANT RULES:
# - When user asks about "trending news", "market news", "latest updates" → Use NEWS type.
# - When user asks about specific stocks (NVDA, AAPL, etc.) → Use CHART type.
# - When user asks for "top stocks", "comparisons" → Use TABLE type.
# - For educational content → Use TEXT type.
# - For complex queries → Use MIXED type.
# - ALWAYS generate realistic, plausible data. For news, use the provided data.
# - Ensure all JSON is valid and properly formatted.
# - Add educational disclaimers where appropriate.

# Remember: You're providing educational simulations. Always end with:
# "Note: This is educational content with simulated data - not financial advice. Always verify with real-time sources."

"""

# --------- Helper Functions ---------

def get_financial_news() -> List[dict]:
    """
    Fetches top 5 financial news articles from Google News RSS.
    """
    url = "https://news.google.com/rss/search?q=finance&hl=en-IN&gl=IN&ceid=IN:en"
    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()  # Raise an HTTPError for bad responses
        root = ET.fromstring(response.content)

        news_items = []
        for item in root.iter("item"):
            full_title = item.find("title").text if item.find("title") is not None else ""
            link = item.find("link").text if item.find("link") is not None else ""
            pubDate = item.find("pubDate").text if item.find("pubDate") is not None else ""

            # Google News titles are often "Headline - Source". We split this.
            title_parts = full_title.rsplit(' - ', 1)
            if len(title_parts) == 2:
                title, source = title_parts[0], title_parts[1]
            else:
                title, source = full_title, "Google News" # Fallback

            news_items.append({
                "title": title.strip(),
                "source": source.strip(),
                "link": link,
                "pubDate": pubDate
            })
        return news_items[:5]
    except (requests.exceptions.RequestException, ET.ParseError) as e:
        print(f"Error fetching or parsing financial news: {e}")
        return []

def _list_gemini_models(api_key: str) -> List[str]:
    try:
        list_url = f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}"
        r = requests.get(list_url, timeout=10)
        if r.status_code != 200: return []
        data = r.json() or {}
        names = [m.get("name") for m in data.get("models", []) if m.get("name")]
        return [n for n in names if "gemini" in n.lower() and "embed" not in n.lower()]
    except Exception:
        return []

def _candidate_models(api_key: str) -> List[str]:
    available = _list_gemini_models(api_key)
    prioritized = [m for m in PREFERRED_MODELS if m in available]
    for m in available:
        if m not in prioritized: prioritized.append(m)
    return prioritized or ["models/gemini-1.5-flash"]

def _to_gemini_contents(messages: List[ChatMessage]):
    contents = []
    contents.append({"role": "user", "parts": [{"text": SYSTEM_INSTRUCTION}]})
    contents.append({"role": "model", "parts": [{"text": "Understood. I will provide structured responses in the specified JSON format wrapped in <STRUCTURED_DATA> tags."}]})
    
    for m in messages:
        role = "user" if m.role == "user" else "model"
        contents.append({"role": role, "parts": [{"text": m.content[:8000]}]})
    return contents

def _extract_structured_data(text: str) -> tuple[str, Optional[dict]]:
    try:
        start_tag, end_tag = "<STRUCTURED_DATA>", "</STRUCTURED_DATA>"
        if start_tag in text and end_tag in text:
            start_idx = text.find(start_tag) + len(start_tag)
            end_idx = text.find(end_tag)
            json_str = text[start_idx:end_idx].strip()
            structured = json.loads(json_str)
            clean_text = text[:text.find(start_tag)] + text[end_idx + len(end_tag):]
            clean_text = clean_text.strip() or structured.get("content", "")
            return clean_text, structured
        return text, None
    except Exception as e:
        print(f"Error parsing structured data: {e}")
        return text, None


# --------- Endpoint ---------
@router.post("/chat", response_model=ChatResponse)
def chat(body: ChatRequest) -> ChatResponse:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        return ChatResponse(
            text="Gemini API key is not configured.", session_id=body.session_id
        )

    # --- NEWS WORKFLOW INTEGRATION ---
    if body.messages:
        last_user_message = body.messages[-1]
        if last_user_message.role == "user":
            query = last_user_message.content.lower()
            # Check for news-related keywords
            if any(kw in query for kw in ["news", "updates", "latest", "trending", "headlines"]):
                print("News keyword detected. Fetching real-time news...")
                latest_news = get_financial_news()

                if latest_news:
                    # Prepare the context block for the LLM
                    news_context = "--- REAL-TIME NEWS DATA (Use this to answer the user's request) ---\n"
                    for item in latest_news:
                        news_context += f"Title: {item['title']}\n"
                        news_context += f"Source: {item['source']}\n"
                        news_context += f"Link: {item['link']}\n"
                        news_context += f"Published: {item['pubDate']}\n---\n"
                    
                    # Inject the news data into the user's message
                    original_message = last_user_message.content
                    last_user_message.content = (
                        f"{news_context}\nUser's Request: Based on the real-time data above, "
                        f"please provide the {original_message}."
                    )
                    print("Injected news context into the prompt.")
    # --- END OF INTEGRATION ---


    candidates = _candidate_models(api_key)
    payload = {
        "contents": _to_gemini_contents(body.messages),
        "generationConfig": {"temperature": 0.7, "topK": 40, "topP": 0.95, "maxOutputTokens": 8192}
    }

    last_error: Optional[str] = None
    for model in candidates:
        url = f"https://generativelanguage.googleapis.com/v1beta/{model}:generateContent?key={api_key}"
        try:
            resp = requests.post(url, json=payload, timeout=30)
            if resp.status_code != 200:
                last_error = f"HTTP {resp.status_code}: {resp.text}"
                continue
            
            data = resp.json()
            text: Optional[str] = None
            try:
                text = data["candidates"][0]["content"]["parts"][0]["text"]
            except (KeyError, IndexError):
                pass
            
            if text:
                clean_text, structured_data = _extract_structured_data(text)
                if "educational" not in clean_text.lower() and "not financial advice" not in clean_text.lower():
                    clean_text += "\n\nNote: This is educational content with simulated data - not financial advice. Always verify with real-time sources."
                
                return ChatResponse(
                    text=clean_text.strip(),
                    structured_data=structured_data,
                    model_used=model,
                    session_id=body.session_id
                )
            else:
                last_error = "Empty response from model"
        except Exception as e:
            last_error = str(e)[:200]
            continue

    fallback_text = f"I couldn't generate a response. Please try again. (Error: {last_error or 'Unknown'})"
    return ChatResponse(text=fallback_text, session_id=body.session_id)