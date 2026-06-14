import logging
from sqlalchemy import select

from app.database import async_session
from app.models import AppSetting
from app.services.ws_client import ws_client

logger = logging.getLogger(__name__)


async def _get_twitter_token() -> str | None:
    async with async_session() as session:
        result = await session.execute(
            select(AppSetting.value).where(AppSetting.key == "twitter_token")
        )
        return result.scalar_one_or_none()


async def ensure_ws_running(db=None):
    token = await _get_twitter_token()
    if token:
        await ws_client.start(token)
        logger.info("WebSocket client started with saved token")
    else:
        logger.info("No twitter_token in DB, WebSocket not started")


async def restart_ws_with_token(token: str):
    await ws_client.restart(token)
    logger.info("WebSocket client restarted with new token")


async def get_ws_status() -> dict:
    return {
        "running": ws_client._running,
    }
