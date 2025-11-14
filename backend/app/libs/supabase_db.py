"""
Lightweight Supabase REST client helpers for profiles and sessions tables.
Requires SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY to be set as secrets.
We use the service role for server-side access; never expose this to the frontend.
"""
from __future__ import annotations

import os
from typing import Any, Dict, List, Optional, Tuple

import requests

SUPABASE_URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
SUPABASE_KEY = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")


def _headers() -> Dict[str, str]:
    if not SUPABASE_KEY:
        raise RuntimeError("SUPABASE_SERVICE_ROLE_KEY not configured")
    return {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
        "Accept": "application/json",
        # Prefer representation for returning rows and upsert behavior when needed
    }


def _base(path: str) -> str:
    if not SUPABASE_URL:
        raise RuntimeError("SUPABASE_URL not configured")
    return f"{SUPABASE_URL}/rest/v1{path}"


# ---------- Profiles ----------

def get_profile(user_id: str) -> Optional[Dict[str, Any]]:
    url = _base("/profiles")
    params = {"user_id": f"eq.{user_id}", "select": "*", "limit": 1}
    r = requests.get(url, headers=_headers(), params=params, timeout=10)
    if r.status_code not in (200, 206):
        raise RuntimeError(f"Supabase get_profile HTTP {r.status_code}: {r.text[:200]}")
    data = r.json() or []
    return data[0] if data else None


def upsert_profile(user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    url = _base("/profiles")
    # Ensure user_id included
    body = {"user_id": user_id, **{k: v for k, v in payload.items() if v is not None}}
    headers = _headers()
    headers["Prefer"] = "resolution=merge-duplicates,return=representation"
    params = {"on_conflict": "user_id"}
    r = requests.post(url, headers=headers, params=params, json=body, timeout=10)
    if r.status_code not in (200, 201):
        raise RuntimeError(f"Supabase upsert_profile HTTP {r.status_code}: {r.text[:200]}")
    data = r.json() or []
    return data[0] if isinstance(data, list) else data


# ---------- Sessions ----------

def list_sessions(user_id: str) -> List[Dict[str, Any]]:
    url = _base("/sessions")
    params = {
        "user_id": f"eq.{user_id}",
        "select": "id,name,messages,created_at,updated_at,last_message_at",
        "order": "created_at.desc",
    }
    r = requests.get(url, headers=_headers(), params=params, timeout=10)
    if r.status_code not in (200, 206):
        raise RuntimeError(f"Supabase list_sessions HTTP {r.status_code}: {r.text[:200]}")
    return r.json() or []


def create_session(user_id: str, name: str, messages: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    url = _base("/sessions")
    headers = _headers()
    headers["Prefer"] = "return=representation"
    body = {
        "user_id": user_id,
        "name": name,
        "messages": messages or [],
    }
    r = requests.post(url, headers=headers, json=body, timeout=10)
    if r.status_code not in (200, 201):
        raise RuntimeError(f"Supabase create_session HTTP {r.status_code}: {r.text[:200]}")
    data = r.json() or []
    return data[0] if isinstance(data, list) else data


def get_session(user_id: str, session_id: str) -> Optional[Dict[str, Any]]:
    url = _base("/sessions")
    params = {
        "id": f"eq.{session_id}",
        "user_id": f"eq.{user_id}",
        "select": "id,name,messages,created_at,updated_at,last_message_at",
        "limit": 1,
    }
    r = requests.get(url, headers=_headers(), params=params, timeout=10)
    if r.status_code not in (200, 206):
        raise RuntimeError(f"Supabase get_session HTTP {r.status_code}: {r.text[:200]}")
    data = r.json() or []
    return data[0] if data else None


def update_session(user_id: str, session_id: str, payload: Dict[str, Any]) -> bool:
    url = _base("/sessions")
    params = {"id": f"eq.{session_id}", "user_id": f"eq.{user_id}"}
    headers = _headers()
    headers["Prefer"] = "return=representation"
    body: Dict[str, Any] = {k: v for k, v in payload.items() if v is not None}
    r = requests.patch(url, headers=headers, params=params, json=body, timeout=10)
    if r.status_code not in (200, 204):
        raise RuntimeError(f"Supabase update_session HTTP {r.status_code}: {r.text[:200]}")
    return True


def delete_session(user_id: str, session_id: str) -> bool:
    url = _base("/sessions")
    params = {"id": f"eq.{session_id}", "user_id": f"eq.{user_id}"}
    headers = _headers()
    headers["Prefer"] = "return=representation"
    r = requests.delete(url, headers=headers, params=params, timeout=10)
    if r.status_code not in (200, 204):
        raise RuntimeError(f"Supabase delete_session HTTP {r.status_code}: {r.text[:200]}")
    return True
