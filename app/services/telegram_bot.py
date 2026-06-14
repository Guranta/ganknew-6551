import logging
import httpx
from sqlalchemy import select

from app.database import async_session
from app.models import AppSetting

logger = logging.getLogger(__name__)


async def _get_setting(key: str) -> str | None:
    async with async_session() as session:
        result = await session.execute(
            select(AppSetting.value).where(AppSetting.key == key)
        )
        row = result.scalar_one_or_none()
        return row


async def _get_tg_config() -> dict:
    bot_token = await _get_setting("tg_bot_token")
    chat_id = await _get_setting("tg_chat_id")
    enabled = await _get_setting("tg_enabled")

    return {
        "bot_token": bot_token or "",
        "chat_id": chat_id or "",
        "enabled": enabled == "true",
    }


async def send_telegram_notification(event: dict):
    config = await _get_tg_config()
    if not config["enabled"] or not config["bot_token"] or not config["chat_id"]:
        return

    event_type = event.get("eventType", "")
    account = event.get("twAccount", "")
    user_name = event.get("twUserName", "")
    content = event.get("content")

    if isinstance(content, dict):
        text = content.get("text", "")
        likes = content.get("favoriteCount", 0)
        retweets = content.get("retweetCount", 0)
        replies = content.get("replyCount", 0)
        tweet_id = content.get("id", "")
        link = f"https://x.com/{account}/status/{tweet_id}" if tweet_id else ""

        message = (
            f"📢 <b>{user_name}</b> (@{account})\n"
            f"🏷 {event.get('eventLabel', event_type)}\n\n"
            f"{text[:2000]}\n\n"
            f"❤️ {likes}  🔁 {retweets}  💬 {replies}\n"
        )
        if link:
            message += f"🔗 <a href=\"{link}\">{link}</a>\n"
    elif isinstance(content, str):
        message = (
            f"📢 <b>{user_name}</b> (@{account})\n"
            f"🏷 {event.get('eventLabel', event_type)}\n\n"
            f"{content[:500]}\n"
        )
    elif isinstance(content, list):
        count = len(content)
        message = (
            f"📢 <b>{user_name}</b> (@{account})\n"
            f"🏷 {event.get('eventLabel', event_type)}\n"
            f"数量: {count}\n"
        )
    else:
        message = (
            f"📢 <b>{user_name}</b> (@{account})\n"
            f"🏷 {event.get('eventLabel', event_type)}\n"
        )

    if event.get("ca"):
        message += f"\n💰 CA: <code>{event['ca']}</code>"

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                f"https://api.telegram.org/bot{config['bot_token']}/sendMessage",
                json={
                    "chat_id": config["chat_id"],
                    "text": message,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": True,
                },
            )
            if resp.status_code != 200:
                logger.warning(f"Telegram API error: {resp.text}")
    except Exception as e:
        logger.error(f"Telegram send error: {e}")


async def test_telegram(bot_token: str, chat_id: str) -> tuple[bool, str]:
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                f"https://api.telegram.org/bot{bot_token}/sendMessage",
                json={
                    "chat_id": chat_id,
                    "text": "✅ Ganknews Telegram 推送测试成功！",
                    "parse_mode": "HTML",
                },
            )
            if resp.status_code == 200:
                return True, "测试成功"
            else:
                data = resp.json()
                return False, data.get("description", f"HTTP {resp.status_code}")
    except Exception as e:
        return False, str(e)
