import logging
from fastapi import APIRouter, Request, Form, Depends, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.database import get_db
from app.models import AppSetting
from app.api.auth import require_auth
from app.services.telegram_bot import test_telegram
from app.services.ws_manager import restart_ws_with_token, get_ws_status

router = APIRouter()
logger = logging.getLogger(__name__)


async def _get_setting(db: AsyncSession, key: str) -> str | None:
    result = await db.execute(select(AppSetting.value).where(AppSetting.key == key))
    return result.scalar_one_or_none()


async def _set_setting(db: AsyncSession, key: str, value: str):
    stmt = pg_insert(AppSetting).values(key=key, value=value)
    stmt = stmt.on_conflict_do_update(
        index_elements=["key"], set_={"value": stmt.excluded.value}
    )
    await db.execute(stmt)
    await db.commit()


@router.get("/api/settings")
async def get_settings(
    request: Request,
    db: AsyncSession = Depends(get_db),
    _auth=Depends(require_auth),
):
    token = await _get_setting(db, "twitter_token")
    tg_bot_token = await _get_setting(db, "tg_bot_token")
    tg_chat_id = await _get_setting(db, "tg_chat_id")
    tg_enabled = await _get_setting(db, "tg_enabled")

    ws_status = await get_ws_status()

    return {
        "has_twitter_token": bool(token),
        "twitter_token_preview": (token[:8] + "..." + token[-4:]) if token else "",
        "tg_bot_token": tg_bot_token or "",
        "tg_chat_id": tg_chat_id or "",
        "tg_enabled": tg_enabled == "true",
        "ws_running": ws_status["running"],
    }


@router.post("/api/settings/token")
async def update_twitter_token(
    request: Request,
    twitter_token: str = Form(...),
    db: AsyncSession = Depends(get_db),
    _auth=Depends(require_auth),
):
    twitter_token = twitter_token.strip()
    if not twitter_token:
        raise HTTPException(status_code=400, detail="Token 不能为空")

    await _set_setting(db, "twitter_token", twitter_token)

    await restart_ws_with_token(twitter_token)

    return {"success": True, "message": "Token 已更新，WebSocket 已重连"}


@router.post("/api/settings/telegram")
async def update_telegram(
    request: Request,
    tg_bot_token: str = Form(""),
    tg_chat_id: str = Form(""),
    tg_enabled: bool = Form(False),
    db: AsyncSession = Depends(get_db),
    _auth=Depends(require_auth),
):
    await _set_setting(db, "tg_bot_token", tg_bot_token.strip())
    await _set_setting(db, "tg_chat_id", tg_chat_id.strip())
    await _set_setting(db, "tg_enabled", "true" if tg_enabled else "false")

    return {"success": True}


@router.post("/api/settings/telegram/test")
async def test_tg_push(
    request: Request,
    db: AsyncSession = Depends(get_db),
    _auth=Depends(require_auth),
):
    bot_token = await _get_setting(db, "tg_bot_token")
    chat_id = await _get_setting(db, "tg_chat_id")

    if not bot_token or not chat_id:
        raise HTTPException(status_code=400, detail="请先填写 Bot Token 和 Chat ID")

    ok, msg = await test_telegram(bot_token, chat_id)
    return {"success": ok, "message": msg}


@router.post("/api/settings/password")
async def update_password(
    request: Request,
    new_password: str = Form(...),
    db: AsyncSession = Depends(get_db),
    _auth=Depends(require_auth),
):
    if len(new_password) < 4:
        raise HTTPException(status_code=400, detail="密码至少4位")

    await _set_setting(db, "access_password", new_password)
    return {"success": True}
