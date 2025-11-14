from typing import Optional, Any
import os
from pydantic import BaseModel
from fastapi import APIRouter
import requests

# yfinance is installed in the environment
try:
    import yfinance as yf
except Exception as e:
    yf = None
    print("yfinance import failed:", e)

router = APIRouter(prefix="/integrations")

# --------- Pydantic models ---------
class GeminiStatus(BaseModel):
    ok: bool
    message: Optional[str] = None

class SupabaseStatus(BaseModel):
    reachable: bool
    auth_ok: bool
    schema_ok: Optional[bool] = None
    message: Optional[str] = None

class MarketDataStatus(BaseModel):
    provider: str = "yfinance"
    ok: bool
    sample_symbol: Optional[str] = None
    last_close: Optional[float] = None
    message: Optional[str] = None

class IntegrationsHealthResponse(BaseModel):
    ok: bool
    gemini: GeminiStatus
    supabase: SupabaseStatus
    market_data: MarketDataStatus


# --------- Helpers ---------

def check_gemini() -> GeminiStatus:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        return GeminiStatus(ok=False, message="GEMINI_API_KEY not set")
    try:
        # 1) List available models to validate key + connectivity
        list_url = "https://generativelanguage.googleapis.com/v1beta/models?key=" + api_key
        list_resp = requests.get(list_url, timeout=8)
        if list_resp.status_code != 200:
            return GeminiStatus(ok=False, message=f"ListModels HTTP {list_resp.status_code}: {list_resp.text[:200]}")
        data = list_resp.json() or {}
        models = [m.get("name") or m.get("displayName") for m in data.get("models", [])]
        if not models:
            return GeminiStatus(ok=False, message="No models returned; key valid but no access?")
        # Prefer a flash model if present, else first model
        preferred = None
        for candidate in [
            "models/gemini-1.5-flash-latest",
            "models/gemini-1.5-flash",
            "models/gemini-1.5-pro-latest",
            "models/gemini-1.5-pro",
        ]:
            if candidate in models:
                preferred = candidate
                break
        if not preferred:
            preferred = models[0]
        # 2) Try a tiny generateContent call on the preferred model (best-effort)
        gen_url = f"https://generativelanguage.googleapis.com/v1beta/{preferred}:generateContent?key=" + api_key
        payload = {
            "contents": [
                {"parts": [{"text": "ping"}]}  # minimal payload
            ]
        }
        gen_resp = requests.post(gen_url, json=payload, timeout=8)
        if gen_resp.status_code == 200:
            return GeminiStatus(ok=True, message=f"Gemini reachable using {preferred}")
        else:
            # If generate fails but ListModels succeeded, we still have connectivity/auth
            return GeminiStatus(
                ok=True,
                message=f"ListModels OK; generateContent failed on {preferred} (HTTP {gen_resp.status_code})"
            )
    except Exception as e:
        return GeminiStatus(ok=False, message=f"Exception: {str(e)[:200]}")


def check_supabase() -> SupabaseStatus:
    url = os.environ.get("SUPABASE_URL")
    service_role = os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
    if not url or not service_role:
        missing = []
        if not url:
            missing.append("SUPABASE_URL")
        if not service_role:
            missing.append("SUPABASE_SERVICE_ROLE_KEY")
        return SupabaseStatus(
            reachable=False,
            auth_ok=False,
            schema_ok=None,
            message=f"Missing secrets: {', '.join(missing)}",
        )
    try:
        rest = url.rstrip("/") + "/rest/v1/profiles?select=user_id&limit=1"
        headers = {
            "apikey": service_role,
            "Authorization": f"Bearer {service_role}",
            "Accept": "application/json",
        }
        r = requests.get(rest, headers=headers, timeout=8)
        # If we got any HTTP response, the endpoint is reachable
        reachable = True
        auth_ok = r.status_code not in (401, 403)
        schema_ok: Optional[bool]
        if r.status_code in (200, 206):
            schema_ok = True
            msg = "Supabase REST reachable; profiles table OK"
        elif r.status_code in (404, 400):
            schema_ok = False
            msg = f"Supabase REST reachable; schema not ready or table missing (HTTP {r.status_code})"
        else:
            schema_ok = None
            msg = f"Supabase REST returned HTTP {r.status_code}: {r.text[:200]}"
        return SupabaseStatus(reachable=reachable, auth_ok=auth_ok, schema_ok=schema_ok, message=msg)
    except Exception as e:
        return SupabaseStatus(reachable=False, auth_ok=False, schema_ok=None, message=f"Exception: {str(e)[:200]}")


def check_yfinance() -> MarketDataStatus:
    if yf is None:
        return MarketDataStatus(provider="yfinance", ok=False, message="yfinance not available")
    symbols = ["AAPL", "MSFT", "RELIANCE.NS"]
    for sym in symbols:
        try:
            t = yf.Ticker(sym)
            # Try fast_info close or last price via history
            last_close = None
            try:
                fi: Any = getattr(t, "fast_info", None)
                if fi and getattr(fi, "last_price", None):
                    last_close = float(fi.last_price)
            except Exception:
                pass
            if last_close is None:
                hist = t.history(period="5d")
                if not hist.empty and "Close" in hist.columns:
                    last_close = float(hist["Close"].dropna().iloc[-1])
            if last_close is not None:
                return MarketDataStatus(provider="yfinance", ok=True, sample_symbol=sym, last_close=last_close, message="OK")
        except Exception as e:
            print(f"yfinance fetch failed for {sym}: {e}")
            continue
    return MarketDataStatus(provider="yfinance", ok=False, message="No symbol returned data (network, symbol, or rate limit?)")


# --------- Endpoint ---------
@router.get("/health", response_model=IntegrationsHealthResponse)
def integrations_health() -> IntegrationsHealthResponse:
    """Health-check for Gemini, Supabase, and Market Data provider (yfinance)."""
    gem = check_gemini()
    supa = check_supabase()
    mkt = check_yfinance()

    overall_ok = gem.ok and supa.reachable and supa.auth_ok and (supa.schema_ok is not False) and mkt.ok
    return IntegrationsHealthResponse(
        ok=overall_ok,
        gemini=gem,
        supabase=supa,
        market_data=mkt,
    )
