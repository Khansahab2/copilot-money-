from typing import Optional, Any
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from app.auth import AuthorizedUser
from app.libs import supabase_db as sdb

router = APIRouter(prefix="/api")


class Profile(BaseModel):
    user_id: str
    risk_level: Optional[str] = None
    capital: Optional[float] = None
    horizon: Optional[str] = None
    preferences: dict[str, Any] = Field(default_factory=dict)
    watchlist: list[str] = Field(default_factory=list)
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class UpsertProfileRequest(BaseModel):
    risk_level: Optional[str] = None
    capital: Optional[float] = None
    horizon: Optional[str] = None
    preferences: Optional[dict[str, Any]] = None
    watchlist: Optional[list[str]] = None


@router.get("/profile", response_model=Profile)
def get_profile(user: AuthorizedUser) -> Profile:
    user_id = user.sub
    try:
        row = sdb.get_profile(user_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    if not row:
        return Profile(user_id=user_id)
    return Profile(
        user_id=row.get("user_id", user_id),
        risk_level=row.get("risk_level"),
        capital=float(row["capital"]) if row.get("capital") is not None else None,
        horizon=row.get("horizon"),
        preferences=row.get("preferences") or {},
        watchlist=row.get("watchlist") or [],
        created_at=row.get("created_at"),
        updated_at=row.get("updated_at"),
    )


@router.post("/profile", response_model=Profile)
def upsert_profile(body: UpsertProfileRequest, user: AuthorizedUser) -> Profile:
    user_id = user.sub
    payload: dict[str, Any] = {
        "risk_level": body.risk_level,
        "capital": body.capital,
        "horizon": body.horizon,
        "preferences": body.preferences,
        "watchlist": body.watchlist,
    }
    try:
        sdb.upsert_profile(user_id, payload)
        row = sdb.get_profile(user_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    if not row:
        return Profile(user_id=user_id)
    return Profile(
        user_id=row.get("user_id", user_id),
        risk_level=row.get("risk_level"),
        capital=float(row["capital"]) if row.get("capital") is not None else None,
        horizon=row.get("horizon"),
        preferences=row.get("preferences") or {},
        watchlist=row.get("watchlist") or [],
        created_at=row.get("created_at"),
        updated_at=row.get("updated_at"),
    )
