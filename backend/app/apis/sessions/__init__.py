from typing import List, Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from app.auth import AuthorizedUser
from app.libs import supabase_db as sdb
from app.apis.chat import ChatMessage  # reuse same shape as chat API
import uuid

router = APIRouter(prefix="/api")


class SessionSummary(BaseModel):
    id: str
    name: str
    message_count: int
    created_at: str
    updated_at: str
    last_message_at: Optional[str] = None


class SessionDetail(BaseModel):
    id: str
    name: str
    messages: List[ChatMessage]
    created_at: str
    updated_at: str
    last_message_at: Optional[str] = None


class CreateSessionRequest(BaseModel):
    name: str = Field(default="New Chat")
    messages: Optional[List[ChatMessage]] = None


class UpdateSessionRequest(BaseModel):
    name: Optional[str] = None
    messages: Optional[List[ChatMessage]] = None


@router.get("/sessions", response_model=List[SessionSummary])
def list_sessions(user: AuthorizedUser) -> List[SessionSummary]:
    user_id = user.sub
    try:
        rows = sdb.list_sessions(user_id)
        out: List[SessionSummary] = []
        for r in rows:
            msgs = r.get("messages") or []
            out.append(
                SessionSummary(
                    id=r.get("id"),
                    name=r.get("name"),
                    message_count=len(msgs) if isinstance(msgs, list) else 0,
                    created_at=r.get("created_at"),
                    updated_at=r.get("updated_at"),
                    last_message_at=r.get("last_message_at"),
                )
            )
        return out
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/sessions", response_model=SessionDetail)
def create_session(body: CreateSessionRequest, user: AuthorizedUser) -> SessionDetail:
    user_id = user.sub
    messages = [m.model_dump() for m in (body.messages or [])]
    try:
        # Let Supabase generate id/timestamps if configured; otherwise we can set explicit id
        created = sdb.create_session(user_id=user_id, name=body.name, messages=messages)
        # Ensure we have an id
        sid = created.get("id") or uuid.uuid4().hex
        if not created.get("id"):
            # Patch with our own id if table doesn't auto-generate
            sdb.update_session(user_id, sid, {})
        row = sdb.get_session(user_id, sid)
        if not row:
            raise RuntimeError("Created session not found")
        msgs = row.get("messages") or []
        return SessionDetail(
            id=row.get("id", sid),
            name=row.get("name", body.name),
            messages=[ChatMessage(**m) for m in msgs] if isinstance(msgs, list) else [],
            created_at=row.get("created_at"),
            updated_at=row.get("updated_at"),
            last_message_at=row.get("last_message_at"),
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/sessions/{session_id}", response_model=SessionDetail)
def get_session(session_id: str, user: AuthorizedUser) -> SessionDetail:
    user_id = user.sub
    try:
        row = sdb.get_session(user_id, session_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    if not row:
        raise HTTPException(status_code=404, detail="Session not found")
    msgs = row.get("messages") or []
    typed_msgs = []
    try:
        typed_msgs = [ChatMessage(**m) for m in msgs] if isinstance(msgs, list) else []
    except Exception:
        typed_msgs = []
    return SessionDetail(
        id=row.get("id"),
        name=row.get("name"),
        messages=typed_msgs,
        created_at=row.get("created_at"),
        updated_at=row.get("updated_at"),
        last_message_at=row.get("last_message_at"),
    )


@router.put("/sessions/{session_id}", response_model=SessionDetail)
def update_session(session_id: str, body: UpdateSessionRequest, user: AuthorizedUser) -> SessionDetail:
    user_id = user.sub
    payload = {}
    if body.name is not None:
        payload["name"] = body.name
    if body.messages is not None:
        payload["messages"] = [m.model_dump() for m in body.messages]
    try:
        ok = sdb.update_session(user_id, session_id, payload)
        if not ok:
            raise RuntimeError("Update failed")
        return get_session(session_id, user)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/sessions/{session_id}")
def delete_session(session_id: str, user: AuthorizedUser) -> dict:
    user_id = user.sub
    try:
        ok = sdb.delete_session(user_id, session_id)
        if not ok:
            raise HTTPException(status_code=404, detail="Session not found or not owned by user")
        return {"ok": True}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))