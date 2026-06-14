import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Request, Form, Depends, HTTPException, Response
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import AppSetting
from itsdangerous import URLSafeSerializer, BadSignature

router = APIRouter()
SECRET_KEY = secrets.token_hex(16)
serializer = URLSafeSerializer(SECRET_KEY, salt="ganknews-session")
COOKIE_NAME = "ganknews_session"


async def get_setting(db: AsyncSession, key: str) -> str | None:
    result = await db.execute(select(AppSetting.value).where(AppSetting.key == key))
    return result.scalar_one_or_none()


async def set_setting(db: AsyncSession, key: str, value: str):
    from sqlalchemy.dialects.postgresql import insert as pg_insert
    stmt = pg_insert(AppSetting).values(key=key, value=value)
    stmt = stmt.on_conflict_do_update(
        index_elements=["key"], set_={"value": stmt.excluded.value}
    )
    await db.execute(stmt)
    await db.commit()


def create_session_cookie() -> str:
    return serializer.dumps({"ts": datetime.now(timezone.utc).isoformat()})


def verify_session(request: Request) -> bool:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return False
    try:
        data = serializer.loads(token, max_age=86400 * 7)
        return True
    except BadSignature:
        return False


async def require_auth(request: Request, db: AsyncSession = Depends(get_db)):
    password = await get_setting(db, "access_password")
    if not password:
        raise HTTPException(status_code=401, detail="Not set up")

    if not verify_session(request):
        raise HTTPException(status_code=401, detail="Not authenticated")
    return True


@router.post("/api/setup")
async def do_setup(
    password: str = Form(...),
    twitter_token: str = Form(...),
    db: AsyncSession = Depends(get_db),
):
    existing = await get_setting(db, "access_password")
    if existing:
        raise HTTPException(status_code=400, detail="Already set up")

    await set_setting(db, "access_password", password)
    await set_setting(db, "twitter_token", twitter_token)

    from app.services.ws_manager import ensure_ws_running
    await ensure_ws_running()

    resp = RedirectResponse("/", status_code=303)
    resp.set_cookie(COOKIE_NAME, create_session_cookie(), max_age=86400 * 7, httponly=True)
    return resp


@router.post("/api/login")
async def do_login(
    password: str = Form(...),
    db: AsyncSession = Depends(get_db),
):
    stored = await get_setting(db, "access_password")
    if not stored:
        raise HTTPException(status_code=303, headers={"Location": "/setup"})

    if password != stored:
        raise HTTPException(status_code=401, detail="密码错误")

    resp = RedirectResponse("/", status_code=303)
    resp.set_cookie(COOKIE_NAME, create_session_cookie(), max_age=86400 * 7, httponly=True)
    return resp


@router.post("/api/logout")
async def logout():
    resp = RedirectResponse("/login", status_code=303)
    resp.delete_cookie(COOKIE_NAME)
    return resp


@router.get("/api/check-setup")
async def check_setup(db: AsyncSession = Depends(get_db)):
    password = await get_setting(db, "access_password")
    token = await get_setting(db, "twitter_token")
    return {
        "is_setup": bool(password),
        "has_token": bool(token),
    }
